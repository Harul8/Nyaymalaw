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


def _live(outside, allowance="1", overrun="10", *, every_account_funded=True):
    spending.turn_on(outside.folder, allowance, overrun)
    live = Gateway(outside.folder, address=ADDRESS, tries=lambda: outside.gateway._tries)
    assert live._openai_at == openai.SERVICE and live._spending is not None
    # Only the destination is the pretend provider's, reached as the real one is: same request, same checks of what comes back.
    live._openai_at, live._connection = outside.provider.at, Connection(outside.folder, str(outside.authorities["public"].list))
    if every_account_funded:
        # These tests are about each matter's limit: every account has more dollars than any matter can use. The account's own grant
        # (DR-044) is tested below with real grants.
        live._spending.dollars.granted = lambda account: 10**12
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
    # Plain words were refused here until DR-046 (22 December 2026), which takes plain text; bytes of no kind NM reads still are.
    assert reader.check(b"plain words, not a PDF", hashlib.sha256(b"plain words, not a PDF").hexdigest())["reading"] == "text-1"
    with pytest.raises(Failure) as kind:
        reader.check(b"MZ\x90\x00 a program", hashlib.sha256(b"MZ\x90\x00 a program").hexdigest())
    assert kind.value.code == "paper.kind_not_read"
    for verdict, code in (("infected", "upload.malware"), ("unknown", "upload.unchecked")):
        refusing = Reader(None, lambda data, verdict=verdict: Clearance(digest, live.SCANNER, live.POLICY, verdict),
                          scanner=live.SCANNER, policy=live.POLICY, cite=live.cite)
        with pytest.raises(Failure) as refused:
            refusing.check(paper, digest)
        assert refused.value.code == code


def test_the_retired_sites_percentage_left(outside):
    """DR-044: Archived/nm/arrive/usage_port.py, percent_left, case for case."""
    for granted, spent, left in ((5_000_000, 0, 100), (5_000_000, 2_500_000, 50), (1_000_000, 999_999, 1), (1_000_000, 1_000_000, 0),
                                 (1_000_000, 1_500_000, 0), (0, 0, 0), (3, 1, 67), (1_000_000, -0, 100)):
        assert spending.percent_left(granted, spent) == left, (granted, spent)
    for wrong in ("0", "-1", "1000.01", "0.0000001", "five"):
        with pytest.raises(ValueError):
            spending.dollars_given(wrong)
    assert spending.dollars_given("5") == 5_000_000 and spending.dollars_given("0.25") == 250_000


def test_an_account_calls_only_within_the_dollars_the_owner_granted_it(outside):
    live = _live(outside, allowance="10", overrun="0", every_account_funded=False)
    dollars = live._spending.dollars
    account, other = identifiers.new("user"), identifiers.new("user")
    with pytest.raises(Failure) as refused:
        outside.call(account=account)  # no answer is queued: nothing may be sent
    assert (refused.value.code, refused.value.kind) == ("access.allowance_used", "AccountGrant") and outside.provider.asked == []
    assert dollars.standing(account) == {"granted": 0, "spent": 0, "left": 0}
    dollars.grant(account, 1_000_000, "the owner's own matters")
    got = outside.call(answered(tokens=(200_000, 1_000_000)), account=account)  # $0.52 at Luna's prices
    standing = dollars.standing(account)
    assert standing["spent"] == got["cost"] == 520_000 and standing["left"] == 48
    # What is left, $0.48, cannot hold another call's most possible cost of the same size: it is not sent.
    with pytest.raises(Failure) as refused:
        outside.call(account=account, material=["x" * 5_000_000])  # at most $0.50 in and $0.016 out: more than is left
    assert refused.value.kind == "AccountGrant" and len(outside.provider.asked) == 1
    outside.call(answered(), account=account)  # a small call still fits
    with pytest.raises(Failure):
        outside.call(account=other)  # another account's grant is its own
    assert dollars.standing(other)["granted"] == 0


def test_a_paper_is_scanned_once_when_uploaded_and_not_again(tmp_path, monkeypatch):
    """The owner's word, 21 December 2026: the scan is made at upload only. A clean scan is noted on the disk, so the other program (web
    server or worker) and a restart take it too. A refused or unfinished check is not noted, and the next check scans again."""
    from nm.paper_reader import Clearance, live

    written, verdicts = [], iter(["unknown", "infected", "clean"])
    monkeypatch.setattr(live, "_scan_once", lambda place, data, digest: (written.append(digest), Clearance(digest, live.SCANNER,
                        live.POLICY, next(verdicts)))[1])
    scan = live.scan_on_access(tmp_path)
    assert scan(b"%PDF a paper").verdict == "unknown" and len(written) == 1
    assert scan(b"%PDF a paper").verdict == "infected" and len(written) == 2
    assert scan(b"%PDF a paper").verdict == "clean" and len(written) == 3  # the upload's own scan
    assert scan(b"%PDF a paper").verdict == "clean" and len(written) == 3  # opening the matter: not scanned again
    another_program = live.scan_on_access(tmp_path)
    assert another_program(b"%PDF a paper").verdict == "clean" and len(written) == 3  # reading it in the worker: not again either
    with pytest.raises(StopIteration):
        another_program(b"%PDF a different paper")  # different bytes are scanned


def test_a_matter_that_has_used_its_allowance_starts_nothing_more(outside):
    live = _live(outside)
    matter = identifiers.new("matter")
    outside.call(answered(tokens=(200_000, 1_000_000)), matter=matter)  # $0.02 + $0.50 at Luna's prices
    outside.call(answered(tokens=(200_000, 1_000_000)), matter=matter)  # now $1.04 used: an actual cost is never hidden
    assert live._spending.report()[0]["used"] == 1_040_000
    with pytest.raises(Failure) as refused:
        outside.call(answered(), matter=matter)
    assert refused.value.kind == "MatterLimit" and len(outside.provider.asked) == 2


def _approved(monkeypatch, version):
    from nm.gateway import approved
    monkeypatch.setitem(approved.APPROVED, version.version, "approved for a test")
    return {"version": version.version, "job": version.job, "model": version.model, "effort": version.effort,
            "instructions": version.instructions}


def _wav(seconds, rate=16000):
    import base64
    import io
    import wave
    made = io.BytesIO()
    with wave.open(made, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(rate)
        sound.writeframes(b"\x00\x00" * int(seconds * rate))
    return base64.b64encode(made.getvalue()).decode("ascii")


def test_a_page_is_shown_to_the_page_reader_and_a_recording_heard_by_the_transcriber_each_at_its_own_price(outside, monkeypatch):
    """DR-046: a picture goes in the page reader's call; a part of a recording goes to the transcription address, priced by the second."""
    from nm.engine.instructions import PAGE_READER, TRANSCRIBER
    live = _live(outside)
    matter, account, turn = identifiers.new("matter"), identifiers.new("user"), identifiers.new("turn")
    picture = "/9j/" + "A" * 40
    read = outside.call(answered('{"text": "RECEIPT", "status": "read", "reason": ""}'), **_approved(monkeypatch, PAGE_READER),
                        material=["Write out this page."], image=picture, matter=matter, account=account, turn=turn, step=f"{turn}/reading/1/1")
    shown = outside.provider.sent()["input"][1]["content"]
    assert shown[-1] == {"type": "input_image", "image_url": "data:image/jpeg;base64," + picture, "detail": "high"}
    assert outside.provider.asked[-1][0] == openai.PATH and read["output"].startswith('{"text"')
    heard = outside.call((200, {}, {"text": "The tenant said the keys were returned."}), **_approved(monkeypatch, TRANSCRIBER),
                         material=[], recording=_wav(61.2), matter=matter, account=account, turn=turn, step=f"{turn}/reading/2/1")
    path, body = outside.provider.asked[-1]
    assert path == openai.TRANSCRIBE and b'name="model"\r\n\r\ngpt-transcribe' in body and b'filename="part.wav"' in body
    assert TRANSCRIBER.instructions.encode("utf-8") in body and outside.provider.headers[-1]["Content-Type"].startswith("multipart/form-data")
    # 62 seconds begun, at $0.0045 a minute: 4,650 millionths of a dollar.
    assert heard == {"output": "The tenant said the keys were returned.", "asks": [], "working": "[]", "model": "gpt-transcribe",
                     "tokens_in": 0, "tokens_out": 0, "cost": 4650}
    assert live._spending.report() == [{"matter": matter, "used": read["cost"] + 4650, "calls": 2, "lost": []}]


def test_a_picture_or_a_recording_goes_to_no_other_job(outside, monkeypatch):
    from nm.engine.instructions import LEAD, PAGE_READER, TRANSCRIBER
    _live(outside)
    lead, reader, hearer = (_approved(monkeypatch, version) for version in (LEAD, PAGE_READER, TRANSCRIBER))
    for wrong in ({**lead, "image": "/9j/AAAA"}, {**lead, "recording": _wav(1)}, {**reader},  {**reader, "recording": _wav(1)},
                  {**hearer}, {**hearer, "image": "/9j/AAAA", "recording": _wav(1)}, {**hearer, "recording": "not a recording"},
                  {**hearer, "model": "luna", "recording": _wav(1)}):
        with pytest.raises(Failure) as refused:
            outside.call(**wrong)
        assert refused.value.code in ("gateway.not_allowed", "gateway.instructions_not_approved", "handover.refused")
    assert outside.provider.asked == []
