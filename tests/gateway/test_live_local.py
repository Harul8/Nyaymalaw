"""The owner's local live route: real-provider calls only with the owner's switch, each held against its matter's allowance, and a lost
call stopping its matter until the owner settles it. The provider here is the pretend one; the route to it is the real one's."""
import json

import pytest

from nm.gateway import Gateway, openai, spending
from nm.gateway.connection import Connection
from nm.gateway.models import MODELS
from nm.shared import identifiers
from nm.shared.failures import Failure
from tests.gateway.conftest import ADDRESS, answered


def _live(outside, allowance="1", overrun="10"):
    spending.turn_on(outside.folder, allowance, overrun)
    live = Gateway(outside.folder, address=ADDRESS, tries=lambda: outside.gateway._tries)
    assert live._openai_at == openai.SERVICE and live._spending is not None
    # Only the destination is the pretend provider's, reached as the real one is: same request, same checks of what comes back.
    live._openai_at, live._connection = outside.provider.at, Connection(outside.folder, str(outside.authorities["public"].list))
    outside.gateway = live
    return live


def test_without_the_owners_switch_nothing_is_sent_to_the_real_provider(outside):
    real = Gateway(outside.folder, address=ADDRESS)
    outside.gateway = real
    with pytest.raises(Failure) as refused:
        outside.call()
    assert refused.value.code == "gateway.not_allowed" and outside.provider.asked == []


def test_a_damaged_switch_refuses_rather_than_guesses(outside):
    (outside.folder / spending.SETTING).write_text(json.dumps({"allowance": 5_000_000, "hard_stop": 1}), encoding="utf-8")
    with pytest.raises(Failure) as refused:
        Gateway(outside.folder, address=ADDRESS)
    assert refused.value.kind == "LiveSettingDamaged"


def test_an_answered_call_is_bounded_and_settled_at_its_actual_cost(outside):
    live = _live(outside)
    matter, account, turn = identifiers.new("matter"), identifiers.new("user"), identifiers.new("turn")
    got = outside.call(answered("Advice.", tokens=(1000, 100)), matter=matter, account=account, turn=turn)
    assert outside.provider.sent()["max_output_tokens"] == spending.OUTPUT_TOKENS
    assert got["cost"] == MODELS["luna"].cost(tokens_in=1000, tokens_out=100, ready=0, kept=0)
    assert live._spending.report() == [{"matter": matter, "used": got["cost"], "calls": 1, "lost": []}]
    # Its words may be released, because this route answered that very step; no other step, account or matter is vouched for.
    assert live.validate_step(account=account, matter=matter, turn=turn, step=f"{turn}/lead/1", job="lead")
    for wrong in ({"step": f"{turn}/lead/2"}, {"account": identifiers.new("user")}, {"matter": identifiers.new("matter")},
                  {"job": "reviewer"}):
        with pytest.raises(Failure):
            live.validate_step(**({"account": account, "matter": matter, "turn": turn, "step": f"{turn}/lead/1", "job": "lead"} | wrong))


def test_a_refused_call_vouches_for_nothing(outside):
    live = _live(outside)
    matter, account, turn = identifiers.new("matter"), identifiers.new("user"), identifiers.new("turn")
    with pytest.raises(Failure):
        outside.call((400, {}, {"error": {"code": "invalid_value"}}), matter=matter, account=account, turn=turn)
    with pytest.raises(Failure):
        live.validate_step(account=account, matter=matter, turn=turn, step=f"{turn}/lead/1", job="lead")


def test_a_lost_answer_keeps_its_hold_and_stops_the_matter_until_the_owner_settles_it(outside):
    live = _live(outside)
    matter, other = identifiers.new("matter"), identifiers.new("matter")
    with pytest.raises(Failure) as lost:
        outside.call(None, matter=matter)
    assert lost.value.kind == "CostNotKnown" and len(outside.provider.asked) == 1  # never sent again by itself
    [row] = live._spending.report()
    assert row["lost"] and row["used"] > 0  # the whole hold stays counted
    with pytest.raises(Failure) as held:
        outside.call(answered(), matter=matter)
    assert (held.value.code, held.value.kind) == ("access.allowance_used", "CostNotKnownHeld") and len(outside.provider.asked) == 1
    outside.call(answered(), matter=other)  # another matter is not stopped
    assert live._spending.reconcile(row["lost"][0], 1234)["used"] == 1234
    outside.call(answered(), matter=matter)
    assert len(outside.provider.asked) == 3


def test_an_answer_that_refuses_the_work_costs_nothing(outside):
    live = _live(outside)
    matter = identifiers.new("matter")
    with pytest.raises(Failure) as refused:
        outside.call((400, {}, {"error": {"code": "invalid_value", "type": "invalid_request_error"}}), matter=matter)
    assert refused.value.code == "gateway.provider_refused"
    assert live._spending.report()[0] | {"matter": None} == {"matter": None, "used": 0, "calls": 1, "lost": []}


def test_a_call_whose_most_possible_cost_would_pass_the_hard_stop_is_not_sent(outside):
    live = _live(outside, allowance="0.01", overrun="0")  # Luna's most possible cost for one call is more than a cent
    with pytest.raises(Failure) as refused:
        outside.call(answered())
    assert (refused.value.code, refused.value.kind) == ("access.allowance_used", "MatterLimit") and outside.provider.asked == []
    assert live._spending.report() == []


def test_papers_are_read_only_with_the_owners_switch_and_only_once_the_scan_clears_them(tmp_path):
    import hashlib

    from nm.installation import make_store
    from nm.paper_reader import Clearance, Reader, live
    from tests.test_s35_intake import _pdf

    folder = tmp_path / "data"
    make_store(folder)
    assert live.live_reader(folder) is None
    spending.turn_on(folder, "1", "10")
    reader = live.live_reader(folder)
    paper = _pdf("A notice that is on no list of approved files.", "Its second page.")
    digest = hashlib.sha256(paper).hexdigest()
    proof = reader.check(paper, digest)  # the real on-access check: written, closed and opened again
    assert proof["scanner"] == live.SCANNER and not list((folder / live.FOLDER).iterdir())
    pages = reader.read(paper, proof)
    assert [page["text"] for page in pages] == ["A notice that is on no list of approved files.", "Its second page."]
    assert all(page["quote"] and page["quote"] in page["text"] for page in pages)
    with pytest.raises(Failure) as kind:
        reader.check(b"plain words, not a PDF", hashlib.sha256(b"plain words, not a PDF").hexdigest())
    assert kind.value.code == "paper.kind_not_read"
    for verdict, code in (("infected", "upload.malware"), ("unknown", "upload.unchecked")):
        refusing = Reader(None, lambda data, verdict=verdict: Clearance(digest, live.SCANNER, live.POLICY, verdict),
                          scanner=live.SCANNER, policy=live.POLICY, cite=live.cite)
        with pytest.raises(Failure) as refused:
            refusing.check(paper, digest)
        assert refused.value.code == code


def test_a_matter_that_has_used_its_allowance_starts_nothing_more(outside):
    live = _live(outside)
    matter = identifiers.new("matter")
    outside.call(answered(tokens=(200_000, 1_000_000)), matter=matter)  # $0.02 + $0.50 at Luna's prices
    outside.call(answered(tokens=(200_000, 1_000_000)), matter=matter)  # now $1.04 used: an actual cost is never hidden
    assert live._spending.report()[0]["used"] == 1_040_000
    with pytest.raises(Failure) as refused:
        outside.call(answered(), matter=matter)
    assert refused.value.kind == "MatterLimit" and len(outside.provider.asked) == 2
