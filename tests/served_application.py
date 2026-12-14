"""The served application on a throwaway store with scripted models, and the helpers its tests share (plan AN.57, piece 57e;
D266). The application is offered to every test as the `served` fixture by tests/conftest.py, which reads this module only when
a test asks for it; a test imports the accounts and helpers from here, never from another test file. Moved here from
tests/test_core_served.py, which about ninety test files borrowed them from. Offline: scripted models, synthetic accounts - it
proves wiring, not legal accuracy.
"""
import struct
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from nm.app import api
from nm.app.composition import Application
from nm.app.main import create_app
from nm.arrive.advocate_contracts import AdvocateIdentity, Enrolment, enrol
from nm.arrive.mail_outbox import FileOutbox
from nm.arrive.store_directory import FileDirectory
from nm.core_engine.retrieval import HybridSearcher
from nm.shared.store_file_store import FileMatterStore

OWNER = "core-owner@example.test"
OTHER = "core-other@example.test"
PASSWORD = "Synthetic-fixture-password-72!"
KEY = "Synthetic-served-store-key-83"


class ScriptedModel:
    """The served application's model (plan R1.3): the kept features these tests serve - accounts, usage, admin, documents,
    the history - make no model call of their own, so any call is a failure of the test, said by its operation. Written fresh
    when the old engine's scripted model went to tests/Archives/old_engine with test_core_turn.py."""
    provider = "scripted"

    def __init__(self, **_ignored):
        self.calls = []

    def context_budget(self, tier):
        return 100_000

    def structured(self, prompt, schema, tier, **kwargs):
        self.calls.append((prompt.operation, prompt.user))
        raise AssertionError(f"No answer is scripted for {prompt.operation}.")


class _NothingHeld:
    """A held-law collection that holds nothing: the served application's search is wired, and finds nothing."""

    def __init__(self, kind):
        self.kind = kind

    def revision(self):
        return "served-fixture"

    def lexical(self, query, depth):
        return []

    def semantic(self, query, depth):
        return []

    def read(self, positions):
        return {}

    def rerank(self, pairs, *, anchors=None):
        return [0.0 for _ in pairs]


def searcher():
    """The served application's search over the held law: wired, holding nothing (no corpus is read offline)."""
    return HybridSearcher({"provision": _NothingHeld("provision"), "judgment": _NothingHeld("judgment")})


def application(tmp_path, monkeypatch):
    """The `served` fixture's body: two enrolled synthetic advocates, the owner signed in; closes its clients afterwards."""
    directory = FileDirectory(tmp_path, key=KEY)
    store = FileMatterStore(tmp_path, key=KEY)
    model = ScriptedModel()
    for who in (OWNER, OTHER):
        directory.enrol(Enrolment(AdvocateIdentity(who, who), enrol(PASSWORD)))
    app = Application(root=Path(__file__).resolve().parents[1], model=model,
        store=store, directory=directory, mail=FileOutbox(tmp_path, key=KEY),
        legal_search=searcher(), audit_root=tmp_path / "audit", environment={
            "NM_MATTER_KEY": KEY, "NM_MATTER_STORE": str(tmp_path),
            "NM_MODEL_PROVIDER": "scripted", "NM_MODEL_ROUTINE": "scripted-1",
            "NM_EMBED_MODEL": "text-embedding-3-large",
            # Like the scripted search, these turns read no corpus: no held Acts, so no
            # time limit is worked out (tests/test_core_calculation.py covers that path).
            "NM_BARE_ACTS_DIR": str(tmp_path / "no-held-acts")})
    monkeypatch.setattr(api, "_application", app)
    asgi = create_app(app)
    clients = []

    def login(who=OWNER, client=None):
        if client is None:
            client = TestClient(asgi)
            clients.append(client)
        reply = client.post("/api/login", headers={"origin": "http://testserver"},
                            json={"advocate_id": who, "password": PASSWORD})
        assert reply.status_code == 200, reply.text
        client.headers.update({"origin": "http://testserver",
                              "x-nm-csrf": client.cookies.get("nm_csrf")})
        return client

    yield SimpleNamespace(app=app, store=store, directory=directory, model=model,
                          client=login(), login=login)
    for client in clients:
        client.close()


def until(test, seconds=15):
    """Whether `test` came true within `seconds`, looked at every twentieth of a second."""
    for _ in range(int(seconds / 0.05)):
        if test():
            return True
        threading.Event().wait(0.05)
    return test()


@pytest.fixture
def split(tmp_path, monkeypatch):
    """A web server whose steps run in a step worker of their own (plan AN.48, 48f4; NM_STEP_WORKER=separate), on one throwaway
    store, the owner signed in on the web server; the worker begins only when `start_worker` is called. Written fresh when the
    old engine's step tests went to tests/Archives/old_engine (plan R1.3): the worker's process machinery is kept."""
    from nm.app.step_worker import StepWorker
    directory, store = FileDirectory(tmp_path, key=KEY), FileMatterStore(tmp_path, key=KEY)
    model = ScriptedModel()
    directory.enrol(Enrolment(AdvocateIdentity(OWNER, OWNER), enrol(PASSWORD)))

    def made(steps):
        return Application(root=Path(__file__).resolve().parents[1], model=model, store=store, directory=directory,
                           mail=FileOutbox(tmp_path, key=KEY), legal_search=searcher(), audit_root=tmp_path / "audit",
                           steps=steps, environment={
                               "NM_MATTER_KEY": KEY, "NM_MATTER_STORE": str(tmp_path), "NM_MODEL_PROVIDER": "scripted",
                               "NM_MODEL_ROUTINE": "scripted-1", "NM_EMBED_MODEL": "text-embedding-3-large",
                               "NM_BARE_ACTS_DIR": str(tmp_path / "no-held-acts"), "NM_STEP_WORKER": "separate"})
    web, worker_app = made("web"), made("worker")
    monkeypatch.setattr(api, "_application", web)
    client = TestClient(create_app(web))
    reply = client.post("/api/login", headers={"origin": "http://testserver"}, json={"advocate_id": OWNER, "password": PASSWORD})
    assert reply.status_code == 200, reply.text
    client.headers.update({"origin": "http://testserver", "x-nm-csrf": client.cookies.get("nm_csrf")})
    worker = StepWorker(worker_app, name="test-worker")
    out = SimpleNamespace(web=web, worker_app=worker_app, worker=worker, client=client, model=model, store=store, thread=None)

    def start_worker():
        worker.start()
        out.thread = threading.Thread(target=worker.run, daemon=True)
        out.thread.start()
    out.start_worker = start_worker
    yield out
    worker.stop()
    client.close()


def saved_conversation(served, *, who=OWNER, message="Inspect this reported account.", turn_id="turn-1", chat_id=None,
                       document_refs=(), marked=True):
    """A conversation saved in the store by the conversation store's own open and commit (plan R1.3, D481), with one answer:
    marked as made by the new engine - as the store's commit marks each the new engine makes (R8.1, D520 (3)) - unless `marked` is
    False, when it is one the old engine made, kept but not shown: saved as that engine saved it, without the mark. document_refs:
    papers the advocate uploaded, sent with its message. Returns its chat id."""
    from dataclasses import replace

    from nm.core_engine import documents
    from nm.core_engine.conversation import MADE_BY, NEW_ENGINE, commit_turn, open_turn
    store = served.store if hasattr(served, "store") else served.app.store
    material = (documents.turn_material([served.app.documents.load(who, ref) for ref in document_refs])
                if document_refs else ())
    context = open_turn(store, advocate_id=who, message=message, turn_id=turn_id, chat_id=chat_id,
                        documents=material)
    commit_turn(store, context, elements=[{"kind": "paragraph", "text": "A saved answer.", "sources": []}],
                activities={}, session_current=lambda: True)
    if not marked:
        matter = store.load(context.matter.id)
        assert matter.intake_answers.get(MADE_BY) == NEW_ENGINE
        unmarked = {key: value for key, value in matter.intake_answers.items() if key != MADE_BY}
        store.commit(replace(matter, intake_answers=unmarked, version=matter.version + 1), expected_version=matter.version)
    return context.chat_id


def use_up(served, who=OWNER, micro_usd=None):
    """One call kept against the account, as the meter keeps each: by default the whole trial (moved here from
    tests/test_usage_is_metered_and_limited.py when that file, which drove the meter through the retired send route, was archived;
    plan R1.5)."""
    from nm.arrive.usage_port import TRIAL_MICRO_USD
    served.app.usage.record(who, {"kind": "structured", "operation": "core_understanding", "tier": "routine",
                                  "model": "gpt-6-luna", "outcome": "ok", "attempts": 1, "tokens_in": 1,
                                  "tokens_out": 1, "cached_tokens": 0, "cache_write_tokens": 0,
                                  "audio_seconds": None, "micro_usd": TRIAL_MICRO_USD if micro_usd is None else micro_usd})


def wav(seconds=1, rate=16000):
    """A silent recording, as a voice note or dictation is sent."""
    samples = b"\x00\x00" * rate * seconds
    return (b"RIFF" + struct.pack("<I", 36 + len(samples)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate,
            rate * 2, 2, 16) + b"data" + struct.pack("<I", len(samples)) + samples)


class Hearing:
    """A transcription model that hears whatever it is told to, or fails as told."""

    def __init__(self, said="The cheque for Rs 4,75,000 came back unpaid on 17 September.", fails=None, languages=("en",)):
        self.said, self.fails, self.languages, self.heard = said, fails, languages, []

    def transcribe(self, audio, *, file_name, media_type, prompt=""):
        from nm.shared.model_port import Transcription
        self.heard.append({"bytes": len(audio), "file_name": file_name, "media_type": media_type, "prompt": prompt})
        if self.fails:
            raise self.fails
        return Transcription(text=self.said, provider="scripted", model="hearing-1", latency_ms=3,
                             languages=self.languages, usage={"type": "duration", "seconds": 1})
