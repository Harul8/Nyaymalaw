"""S34: No actual model route until the complete first-use protection is proved."""
import pytest

from nm.gateway import Gateway, approved, keys
from nm.gateway.connection import Service, Connection
from nm.shared.failures import Failure
from tests.gateway.conftest import answered


@pytest.mark.parametrize("destination", [Service("api.openai.com"), Service("example.test", 1443), Service("localhost", 443)])
def test_live_or_unqualified_route_refused_before_keys_and_transport(outside, monkeypatch, destination):
    outside.gateway = Gateway(outside.folder, openai_at=destination,
                              public_list=str(outside.authorities["public"].list))
    def denied(*args, **kwargs):
        raise AssertionError("Unsafe access before actual first-use evidence")
    monkeypatch.setattr(keys, "find", denied)
    monkeypatch.setattr(Connection, "ask", denied)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        outside.call()
    assert outside.provider.asked == []
    assert outside.rows("SELECT outcome, size FROM outgoing") == [{"outcome": "refused", "size": 0}]


def test_unknown_reply_is_not_resent_by_same_gateway_try(outside):
    # Explicit local fixture only, with a held response. No actual charge or proof.
    with pytest.raises(Failure) as failed:
        outside.call(None, answered("Would be a duplicate if retried"))
    assert failed.value.kind == "CostNotKnown"
    assert len(outside.provider.asked) == 1 and not outside.waited
    assert len(outside.provider.answers) == 1
    assert outside.rows("SELECT outcome, code FROM outgoing") == [
        {"outcome":"failed", "code":"gateway.provider_temporary"}]


def test_withdrawn_destination_is_refused_before_any_new_dispatch(outside, monkeypatch):
    outside.gateway._offline_model_fixture = None
    def denied(*args, **kwargs):
        raise AssertionError("No key access without route authority")
    monkeypatch.setattr(keys, "find", denied)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        outside.call()
    assert not outside.provider.asked

def test_withdrawal_during_backoff_prevents_followup(outside):
    def withdraw(seconds):
        outside.waited.append(seconds)
        outside.gateway._offline_model_fixture = None
    outside.gateway._tries._sleep = withdraw
    with pytest.raises(Failure, match="gateway.not_allowed"):
        outside.call((429, {}, {"error": {"code": "busy"}}), answered("Second"))
    assert len(outside.provider.asked) == 1 and outside.waited
    assert outside.rows("SELECT outcome, size FROM outgoing ORDER BY rowid")[-1] == {"outcome": "refused", "size": 0}


def test_different_actual_model_is_refused(outside):
    with pytest.raises(Failure, match="gateway.not_allowed"):
        outside.call(answered("Wrong model", model="gpt-6.1-terra"))
    assert len(outside.provider.asked) == 1

def test_withdrawn_instruction_during_backoff_refuses_the_next_start(outside):
    def withdraw(seconds):
        outside.waited.append(seconds)
        approved.APPROVED.pop(outside.version, None)
    outside.gateway._tries._sleep = withdraw
    with pytest.raises(Failure, match="gateway.instructions_not_approved"):
        outside.call((429, {}, {"error": {"code": "busy"}}), answered("Second"))
    assert len(outside.provider.asked) == 1
    assert outside.rows("SELECT outcome, size FROM outgoing ORDER BY rowid")[-1] == {"outcome": "refused", "size": 0}
