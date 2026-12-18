"""S1 P2 → P5. Only the synthetic effect and its receipt are in memory. Durable return at S3."""
import sqlite3
from contextlib import closing
from dataclasses import replace
from functools import wraps
from datetime import datetime, timedelta

import pytest

from nm import installation
from nm.matter_store.cards import H3
from nm.records.book import Book
from nm.records.cards import H34
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.shared.operation import Authority, Receipt, Release, Request, body_digest
from tests.records.test_recovery import events

NOW = datetime(2026, 12, 18, 9, tzinfo=clock.INDIA)
RELEASE = Release((("H3", H3.version), ("H34", H34.version)), 1, 1, 1, 1, 1)
MARKER = "PrivateFixtureMarker"


class Local:
    def __init__(self, folder):
        self.key = installation.make_store(folder)
        self.book = Book.in_folder("worker", folder)
        self.path = folder / "records.db"
        self.right = Authority(identifiers.new("user"), identifiers.new("session"), identifiers.new("matter"), 2, 3)
        self.current = self.right
        self.effects = []
        self.receipts = {}
        self.body = dict(account=self.right.principal, matter=self.right.scope, request=identifiers.new("request"), words=MARKER, expected_revision=1)
        self.request = Request("H3", H3.version, self.body["request"], "front door", "matter store", "send", self.right,
                               identifiers.new("event"), NOW + timedelta(seconds=15), body_digest(self.key, self.right, self.body))
        self.crossings = 0

    def effect(self, **body):
        self.effects.append(body["request"])
        return dict(matter=self.right.scope, entry="M1", turn=identifiers.new("turn"), joined="new turn", state="waiting", ahead=0)

    def send(self, request, body, side="caller", release=RELEASE):
        # On receiver probes only, change the message in transit after the real caller has checked it.
        outbound, fields = (self.request, self.body) if side == "receiver" else (request, body)
        at = "front door"

        def receive(**given):
            RELEASE.check(release if side == "receiver" else RELEASE, H3)
            request.check(H3, "send", given, self.current, self.key)
            if (given["account"], given["matter"], given["request"]) != (
                    self.current.principal, self.current.scope, request.operation):
                raise Failure("handover.refused")
            known = self.receipts.get(request.operation)
            if known is not None:
                if known[0] != request:
                    raise Failure("handover.refused")
                return known[1]
            answer = self.effect(**given)
            self.receipts[request.operation] = request, answer
            return answer

        receive = H3.provides("send", receive)

        @wraps(receive)
        def transfer(**given):
            nonlocal at
            at = "matter store"
            self.crossings += 1
            return receive(**(body if side == "receiver" else given))

        try:
            RELEASE.check(release if side == "caller" else RELEASE, H3)
            outbound.check(H3, "send", fields, self.current, self.key)
            result = H3.uses("send", transfer)(**fields)
            reply = Receipt(request.operation, 1, "completed", "saved", "view", result["turn"])
            reply.check(request.operation)
            return reply
        except Failure as error:
            self.book.record_failure(error, part=at, step="H3 send", belongs_to=self.request.operation)
            raise


@pytest.fixture
def local(tmp_path):
    with clock.set_to(NOW):
        example = Local(tmp_path / "invented")
        try:
            yield example
        finally:
            example.book.close()


def test_lost_acknowledgement_and_collision(local):
    a, request = local.body, local.request
    first = local.send(request, a)
    assert local.send(request, dict(reversed(list(a.items())))) == first
    b = a | {"words": "A different valid message"}
    with pytest.raises(Failure):
        local.send(replace(request, digest=body_digest(local.key, local.right, b)), b)
    assert len(local.effects) == 1 and local.send(request, a) == first
    b["request"] = identifiers.new("request")
    new = replace(request, operation=b["request"], digest=body_digest(local.key, local.right, b))
    assert local.send(new, b).reference != first.reference and local.effects == [request.operation, new.operation]
    assert MARKER not in repr(first) and request.digest not in repr(first)


@pytest.mark.parametrize("change", ["principal", "proof", "scope", "epoch", "generation", "absent", "foreign", "expired"])
def test_renew_authority_before_replay(local, change):
    request = local.request
    first = local.send(request, local.body)
    body = local.body.copy()
    submitted = request
    if change == "foreign":
        body["matter"] = identifiers.new("matter")
        submitted = replace(request, digest=body_digest(local.key, local.right, body))
    elif change == "absent":
        local.current = None
    elif change != "expired":
        value = 6 if change in ("epoch", "generation") else identifiers.new(
            {"proof": "session", "principal": "user", "scope": "matter"}[change])
        local.current = replace(local.right, **{change: value})
    with clock.set_to(request.deadline if change == "expired" else NOW), pytest.raises(Failure) as caught:
        local.send(submitted, body)
    assert MARKER not in str(caught.value) and first.reference not in str(caught.value)
    local.current = local.right
    assert local.send(request, local.body) == first and len(local.effects) == 1


@pytest.mark.parametrize("side", ["caller", "receiver"])
@pytest.mark.parametrize("fault", ["shape", "private", "digest", "revision", "destination", "caller", "purpose", "deadline",
                                    "card", "operation", "correlation", "cards", "database", "job", "checkpoint", "view", "evidence"])
def test_f28(local, tmp_path, capsys, side, fault):
    r, b, release = local.request, local.body.copy(), RELEASE
    if fault == "shape":
        b["words"] = 9
    elif fault == "private":
        b[MARKER] = MARKER
    elif fault in vars(RELEASE):
        release = replace(RELEASE, **{fault: (("H3", H3.version - 1),) if fault == "cards" else 2})
    else:
        r = replace(r, **{fault: {"revision": H3.version - 1, "deadline": NOW}.get(fault, MARKER)})
    with pytest.raises(Failure, match="handover.refused") as caught:
        local.send(r, b, side, release)
    assert len(events(local.path)) == 1 and not local.effects
    assert local.crossings == int(side == "receiver")
    with closing(sqlite3.connect(local.path)) as db:
        assert db.execute("SELECT code, outcome, belongs_to, part FROM event").fetchall() == [
            ("handover.refused", "refused", local.request.operation, "front door" if side == "caller" else "matter store")]
    captured = capsys.readouterr()
    sinks = (repr(vars(caught.value)) + str(caught.value) + captured.err + captured.out).encode()
    for path in tmp_path.rglob("*"):
        if path.is_file():
            sinks += path.read_bytes()
    for private in (MARKER, local.request.digest, local.right.proof):
        assert private.encode() not in sinks
    assert local.send(local.request, local.body).outcome == "completed"
    assert len(local.effects) == 1


def test_pending_is_not_an_incident_and_unmapped_is_refused(local):
    r = local.request
    RELEASE.check(RELEASE, H34)
    waiting = Receipt(r.operation, 1, "pending", "waiting", "check status")
    waiting.check(r.operation)
    for reason in ("not.mapped", "access.code_refused", "access.codes_limit", "web.not_asked"):
        with pytest.raises(Failure):
            replace(waiting, outcome="held", reason=reason, action="reconcile").check(r.operation)
    replace(waiting, outcome="held", reason="store.busy", action="reconcile").check(r.operation)
    assert not events(local.path) and not local.effects


def test_empty_proof_even_when_both_ends_match(local):
    local.current = replace(local.right, proof="")
    with pytest.raises(Failure):
        local.send(replace(local.request, authority=local.current), local.body)
    assert not local.effects


@pytest.mark.parametrize("side", ["worker", "web server"])
@pytest.mark.parametrize("field", list(vars(RELEASE)))
def test_start_mismatch_blocks_both_program_fixtures(local, side, field):
    programs = {"worker": RELEASE, "web server": RELEASE}
    programs[side] = replace(RELEASE, **{field: (("H3", H3.version - 1),) if field == "cards" else 2})
    with pytest.raises(Failure):
        for manifest in programs.values():
            RELEASE.check(manifest, H3)
            RELEASE.check(manifest, H34)
        local.send(local.request, local.body)
    assert not local.crossings and not local.effects
