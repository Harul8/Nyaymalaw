"""Shared pytest setup: the import path, the superseded-test skips and the wired app.

The eval-result recorder and the Class-A evidence writer that once lived here fed
the old trace and control-plane tools; both were deleted with those tools on
19 October 2026 (owner decision P24).
"""
from __future__ import annotations

#: THE TREE AS IT WAS WHEN THIS SESSION STARTED.
#:
#: `conftest.py` is imported before any test module, so this is the state the
#: modules under test were imported from -- which is the only thing a
#: comparison against a module-level fingerprint can honestly be about.
#:
#: MEASURED HERE BECAUSE THE ALTERNATIVE FAILED TWICE. The test that uses it
#: read the fingerprint twice in adjacent statements and skipped if they
#: differed, which sees a tree moving during those microseconds and nothing
#: else. An edit made ninety seconds into a two-minute run, finished before
#: the test is reached, agrees with itself perfectly and reports the editor as
#: a defect.
try:
    from nm.shared.identity_contracts import source_fingerprint as _fingerprint

    SESSION_TREE = _fingerprint()
except Exception as exc:  # noqa: BLE001 -- NOT ASSESSED, said as a value
    SESSION_TREE = f"unknown: {type(exc).__name__}"


import os
from pathlib import Path

import pytest

#: BK-31. The optional invited lane uses an invitation the operator issued for
#: that one advocate. Public email registration has separate dedicated tests.
#:
#: THERE IS NO FIXTURE-WIDE VALUE ANY MORE, and its absence is the point. A
#: single `ENROLMENT_CODE` shared by the whole suite was the test-shaped
#: version of the defect BK-31 closed: one string that enrolled anybody, any
#: number of times. An invitation is minted for one identity, expires, and is
#: spent on first use, so a test that registers asks `client.invite(...)` for
#: its own -- and a test about a stranger simply does not.
INVITED_BY = "fixture-operator"

ROOT = Path(__file__).resolve().parents[1]


def pytest_configure(config):
    config.addinivalue_line("markers", "eval_id(*ids): eval ids this test exercises")
    # A CHILD PROCESS IMPORTS FROM THE SAME PATH AS THIS SESSION. pytest puts
    # pyproject's `pythonpath` (the root and backend/) on sys.path, which a
    # `python -c "import nm..."` child does not inherit. Handing the same entries
    # to the environment keeps pyproject the one owner of where the package lives.
    inherited = [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]
    configured = [str(p) for p in config.getini("pythonpath")]
    os.environ["PYTHONPATH"] = os.pathsep.join(
        dict.fromkeys([*configured, *inherited]))


def pytest_collection_modifyitems(config, items):
    """THE TESTS WHOSE RULE THE OWNER SUPERSEDED (LB-76, 30 September 2026) are skipped
    with what they depend on said -- from ONE list, `tests/superseded_by_lb76.py`, so
    the whole population is read in one place and none is silently lost."""
    from tests.superseded_by_lb76 import SUPERSEDED

    for item in items:
        why = SUPERSEDED.get(item.nodeid)
        if why is not None:
            item.add_marker(pytest.mark.skip(
                reason=f"LB-76 (owner, 30 September 2026): not run per message -- {why}"))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    # THE PHASE RESULT, WHERE A FIXTURE CAN SEE IT. BK-30's journey suite
    # writes a screenshot and the page's HTML for any failed phase, and a
    # fixture's teardown cannot otherwise tell a pass from a failure. The
    # hook has to live HERE: `pytest_runtest_makereport` defined in a test
    # module is silently not a hook, so the attribute was never set and every
    # phase errored in teardown instead of reporting.
    setattr(item, f"rep_{report.when}", report)


# ----------------------------------------------- scripted writers, turn v8 ---

def placed_as_v13(operation, payload, data):
    """A scripted writer's output written for writer v12, as writer v13 asks for it (AN.6,
    24 Oct 2026): the turn now writes each section for the advocate and placed. Only output
    that names no place at all is given places - a script that places its units, or leaves out
    the row on purpose, is left as written - and nothing is reworded: a dispute's first summary
    (or its first unit that is no question) is its row's line on what to do, a question an ask,
    a next step a next step, a limitation what could still go wrong, the rest advice. An
    overview's greeting becomes a summary, and its first next step (or its first unit) the line
    on what to do first."""
    from copy import deepcopy

    if not isinstance(data, dict) or not isinstance(data.get("units"), list):
        return data
    units = [unit for unit in data["units"] if isinstance(unit, dict)]
    if len(units) != len(data["units"]) or any("place" in unit for unit in units):
        return data
    data = deepcopy(data)
    if operation == "core_response_overview":
        for unit in data["units"]:
            if unit.get("kind") == "greeting":
                unit["kind"] = "summary"
        steps = [unit for unit in data["units"] if unit.get("kind") == "next_step"]
        for unit in steps[1:]:
            unit["kind"] = "summary"
        if not steps and data["units"]:
            data["units"][0]["kind"] = "next_step"
        return data
    dispute = (payload.get("this_part") or {}).get("dispute") is not None
    row = next((unit for unit in data["units"] if unit.get("kind") == "summary"), None) or next(
        (unit for unit in data["units"] if unit.get("kind") != "question"), None) if dispute else None
    for unit in data["units"]:
        unit["place"] = ("row_action" if unit is row else "ask" if unit.get("kind") == "question"
                         else "next_steps" if unit.get("kind") == "next_step"
                         else "risks" if unit.get("kind") == "limitation" else "advice")
    data.setdefault("by_when", None)
    return data


def read_as_v11(data):
    """A scripted review written for review v10, as review v11 asks for it: each suggestion is to
    add or put better, and no folded paragraph is kept shown. A script written for v11, or one
    that is malformed on purpose, is left as written."""
    from copy import deepcopy

    if (not isinstance(data, dict) or "keep_shown" in data or not isinstance(data.get("could_be_better"), list)
            or not all(isinstance(point, dict) for point in data["could_be_better"])):
        return data
    data = deepcopy(data)
    data["keep_shown"] = []
    for point in data["could_be_better"]:
        point.setdefault("change", "add_or_put_better")
    return data


class SecondLookAsRewrite:
    """A scripted model that knows no second look (writer v14, plan AN.28) answers one as its writer's next round:
    it is asked to write the piece again, and each paragraph at fault is rewritten as the paragraph in the same place
    of what it writes - as a v13 rewrite would have replaced it. A paragraph it writes no counterpart for gets no
    repair and stays at fault. Every other call goes to the model as it is; a model that knows the second look
    (knows_second_look) answers it itself."""

    def __init__(self, model):
        self._model = model

    def __getattr__(self, name):
        return getattr(self._model, name)

    def structured(self, prompt, schema, tier, **kwargs):
        if prompt.operation != "core_response_repair" or getattr(self._model, "knows_second_look", False):
            return self._model.structured(prompt, schema, tier, **kwargs)
        import dataclasses
        import json

        from nm.core_engine import response_writer
        from nm.shared.model_port import Prompt
        payload = json.loads(prompt.user)
        if isinstance(getattr(self._model, "second_looks", None), list):
            self._model.second_looks.append(payload["to_check"])  # what a test may read of each second look
        overview = payload["what_you_wrote"]["piece"].startswith("the overview")
        operation = "core_response_overview" if overview else "core_response_writer"
        asked = {key: value for key, value in payload.items() if key not in ("what_you_wrote", "your_paragraphs", "to_check")}
        written = self._model.structured(Prompt(system="", user=json.dumps(asked), operation=operation),
                                         response_writer.OVERVIEW_SCHEMA_V13 if overview else response_writer.PART_SCHEMA_V13,
                                         tier, **kwargs)
        data = placed_as_v13(operation, asked, written.data)
        units = data.get("units", []) if isinstance(data, dict) else []
        repairs = []
        for entry in payload["to_check"]:
            position = int(entry["paragraph"][1:])
            if position <= len(units):
                repairs.append({"paragraph": entry["paragraph"], "action": "rewrite", "rewritten": units[position - 1],
                                "why": "Written again.", "page_words": None, "question": None})
        return dataclasses.replace(written, data={"repairs": repairs})


class CaseSetOutAsNothing:
    """A scripted model that knows no case step (turn v10, plan AN.35, piece 35c2) answers it as a model shown no law that
    bears on its dispute would: no element, nothing to get, nothing the other side relies on; one that knows no further search
    (research v16, piece 35d) finds no law still missing; one that knows no question step (plan AN.37, piece 37d) asks nothing. Every other call goes to the model as it is; a model that knows the
    case step (knows_the_case) or the further search (knows_further) answers it itself."""

    def __init__(self, model):
        self._model = model

    def __getattr__(self, name):
        return getattr(self._model, name)

    def structured(self, prompt, schema, tier, **kwargs):
        from nm.shared.budget_contracts import Completion
        from nm.shared.model_port import ModelResult, Usage
        if prompt.operation == "core_questions" and not getattr(self._model, "knows_questions", False):
            # Plan AN.37 (piece 37d): a model that knows no question step asks nothing, as most messages need.
            return ModelResult(None, {"questions": []}, tier, "synthetic", "fixture", Usage(1, 1, 0), 0,
                               completion=Completion.COMPLETE)
        if prompt.operation == "core_research_further" and not getattr(self._model, "knows_further", False):
            # Research v16 (AN.35, piece 35d): a model that knows no further search finds no law still missing.
            return ModelResult(None, {"questions": []}, tier, "synthetic", "fixture", Usage(1, 1, 0), 0,
                               completion=Completion.COMPLETE)
        if prompt.operation == "core_case_review" and not getattr(self._model, "knows_the_review", False):
            # Plan AN.51 (D290): a model that knows no review of the case's account finds nothing wrong in it.
            return ModelResult(None, {"faults": []}, tier, "synthetic", "fixture", Usage(1, 1, 0), 0, completion=Completion.COMPLETE)
        if prompt.operation not in ("core_case", "core_case_check") or getattr(self._model, "knows_the_case", False):
            return self._model.structured(prompt, schema, tier, **kwargs)
        # Every list the case's schema asks for, empty: v2's, and from plan AN.49 (D291) the gathered account's too.
        return ModelResult(None, {key: [] for key in schema["required"]}, tier, "synthetic", "fixture", Usage(1, 1, 0), 0,
                           completion=Completion.COMPLETE)


@pytest.fixture(autouse=True)
def scripted_writers_write_as_v13(monkeypatch):
    """Every scripted writer reached through a turn's calls is read as writer v13 asks
    (placed_as_v13), so the tests of the loop, the turn and the served app run the live path."""
    import dataclasses
    import json

    from nm.core_engine import calls, response_writer

    original = calls.TurnCalls.structured
    constructed = calls.TurnCalls.__init__

    def init(self, model, **kwargs):
        # Turn v9 (AN.28): a scripted model that knows no second look answers it as its next rewrite.
        # Turn v10 (AN.35): one that knows no case step sets out nothing for it.
        constructed(self, model if isinstance(model, SecondLookAsRewrite) else SecondLookAsRewrite(CaseSetOutAsNothing(model)),
                    **kwargs)
    monkeypatch.setattr(calls.TurnCalls, "__init__", init)

    from nm.core_engine import response_review

    def structured(self, prompt, schema, tier, *, max_tokens):
        receipt = original(self, prompt, schema, tier, max_tokens=max_tokens)
        if schema in (response_review.SCHEMA_V11, response_review.SCHEMA_V12) and receipt.usable:
            reviewed = read_as_v11(receipt.data)
            if reviewed is not receipt.data:
                receipt = dataclasses.replace(receipt, data=reviewed)
                self.last_output = reviewed
        # Writer v15 (plan AN.35, piece 35c3a) asks for a section as v13 does, without its checklist.
        if schema in (response_writer.PART_SCHEMA_V13, response_writer.PART_SCHEMA_V15,
                      response_writer.OVERVIEW_SCHEMA_V13) and receipt.usable:
            placed = placed_as_v13(prompt.operation, json.loads(prompt.user), receipt.data)
            if placed is not receipt.data:
                receipt = dataclasses.replace(receipt, data=placed)
                self.last_output = placed
        return receipt
    monkeypatch.setattr(calls.TurnCalls, "structured", structured)
    yield


# --------------------------------------------------------------- the wire ---

@pytest.fixture
def scripted_application_environment(monkeypatch):
    """Make composition deterministic without reading a developer ``.env``.

    Class A may construct the real application with scripted ports, but it may
    not borrow a provider choice, API credential or matter key from the machine
    running it. Tests that instantiate ``Application`` directly opt into this
    explicit synthetic profile.
    """
    from tests.turn_contract_fixtures import KEY

    monkeypatch.setenv("NM_MATTER_KEY", KEY)
    monkeypatch.setenv("NM_MODEL_PROVIDER", "scripted")
    # Synthetic profile explicitly rehearses mailbox proof in a sealed local
    # outbox. Production registration remains disabled without real delivery.
    monkeypatch.setenv('NM_PUBLIC_REGISTRATION', 'local-test')
    monkeypatch.setenv("NM_MODEL_ROUTINE", "scripted-1")
    monkeypatch.setenv("NM_EMBED_MODEL", "text-embedding-3-large")
    monkeypatch.delenv("NM_MODEL_API_KEY", raising=False)
    monkeypatch.delenv("NM_MODEL_JUDGE", raising=False)
    monkeypatch.delenv("NM_MODEL_HARD", raising=False)


@pytest.fixture
def wired(client):
    """THE APPLICATION THIS TEST'S CLIENT SERVES. Ask for it; never import it.

    A step that does `from nm.app.api import application` itself gets whatever
    was wired LAST -- which inside a suite is A PREVIOUS TEST'S application.
    Patching that changes nothing about the app under test, and the patch is
    not lost loudly: the route goes on using the real adapter.

    MEASURED 18 September 2026 on F-C-03. The live-dictation step patched
    `application().live_dictation.inner` with a stand-in, the socket then ran
    the REAL speech model, and the words came back empty -- `['', '']` instead
    of the stand-in's words. Run alone, the same step raised "no application
    wired", which is the same defect being honest. `client` is what wires one,
    so depending on this fixture makes the order structural instead of
    incidental.
    """
    from nm.app.api import application

    return application()


@pytest.fixture
def client(tmp_path, monkeypatch, scripted_application_environment):
    """Drives the real ASGI app.

    Shared here rather than owned by one test file, because "every guard is
    reached by a test that drives the SERVED PATH" (E-014) is a rule for the
    whole suite -- and a fixture only one file can reach quietly limits how
    many guards are checked on the wire.
    """
    from fastapi.testclient import TestClient

    from nm.app.composition import Application
    from nm.app.main import create_app
    from nm.shared.model_config import ModelConfig, TierConfig
    from nm.shared.model_port import Tier
    from nm.shared.model_scripted import ScriptedModelAdapter
    from nm.shared.store_file_store import FileMatterStore
    from tests.turn_contract_fixtures import KEY

    # Long enough for `enrol`, which refuses under twelve characters.
    # Satisfies every clause `advocate.enrol` enforces. It read
    # "fixture-password-not-a-secret" until 6 September 2026 -- long
    # enough, with no capital and no digit -- and a shared fixture that
    # stops satisfying the rule fails every test that signs in, at the
    # fixture rather than at the assertion, which is the hardest place to
    # read a failure from.
    password = "Fixture-password-not-a-secret-1"

    # BK-31 needs no environment variable now. The roster is controlled by
    # invitations the operator issues into the directory itself, so there is
    # no installation-wide secret to configure -- and therefore none to leak,
    # replay, or leave set in a deploy script.
    config = ModelConfig(tiers={
        Tier.ROUTINE: TierConfig(Tier.ROUTINE, "scripted", "scripted-1", None, None),
        Tier.EMBED: TierConfig(Tier.EMBED, "scripted", "text-embedding-3-large",
                               None, None),
    })
    # A1. THE FIXTURE SIGNS IN, because there is no other way in now.
    #
    # `advocate_id` used to be a query parameter, so every test asserted its
    # own identity and the product believed it. A fixture that still worked
    # without authenticating would mean the suite drives a path no advocate
    # can, which is the "correct in the core, wrong on the wire" gap CLAUDE.md
    # §8 is about -- and it is exactly where B-082 lived.
    from nm.arrive.advocate_contracts import AdvocateIdentity, Enrolment, enrol
    from nm.arrive.mail_outbox import FileOutbox
    from nm.arrive.store_directory import FileDirectory

    directory = FileDirectory(tmp_path, key=KEY)
    # THE FIXTURE'S OWN OUTBOX. Without it the application would compose its
    # default outbox under the repository's `.nm/`, and a reset link from a test
    # would land beside the operator's real data.
    outbox = FileOutbox(tmp_path, key=KEY)
    application = Application(
        store=FileMatterStore(tmp_path, key=KEY),
        directory=directory, mail=outbox, legal_search=None,
        model=ScriptedModelAdapter(config, responses={
            "__default__": "Issue the statutory notice and diarise the window."}))

    def as_a_browser(tc):
        """Send what a browser sends: an Origin, and the CSRF value it can read.

        BK-31-AC20 put `csrf_protected` on every cookie-authenticated unsafe
        route, and nine existing tests went 403 -- because they POST with no
        `Origin` header at all, which no browser has ever done. The tests were
        exercising a shape the product does not receive.

        SO THE FIXTURE LEARNS TO BE A BROWSER, in ONE place, rather than nine
        files each remembering two headers. A per-test edit would have been
        nine chances to forget and no mechanism for the tenth.

        It reads `nm_csrf` from the client's own cookie jar exactly as page
        script does -- it does not compute the token from the session, because
        that would prove the derivation agrees with itself rather than that the
        server hands the browser a usable value.
        """
        def carry_browser_headers(request):
            if request.method in ("POST", "PUT", "PATCH", "DELETE"):
                request.headers.setdefault("origin", str(tc.base_url).rstrip("/"))
                value = tc.cookies.get("nm_csrf")
                if value and "x-nm-csrf" not in request.headers:
                    request.headers["x-nm-csrf"] = value

        tc.event_hooks["request"].append(carry_browser_headers)
        return tc

    c = as_a_browser(TestClient(create_app(application)))

    def invite(email: str, *, name: str = "", enrolment: str = "",
               practice: str = "", firm_id: str = "",
               issued_by: str = INVITED_BY, at=None) -> str:
        """Issue one invitation and return the token, ONCE. BK-31.

        THE SAME CALL THE OPERATOR MAKES. `operations/invite.py` builds an
        `AdvocateIdentity` and hands it to `directory.issue_invitation`, and so
        does this -- so a test drives the real issuing path rather than a
        fixture's idea of it. The identity here must match what the
        registration will offer, because the adapter binds the invitation to
        the whole identity and not merely to the address.
        """
        from nm.arrive.advocate_contracts import AdvocateIdentity, canonical_id, utcnow
        canonical = canonical_id(email)
        return directory.issue_invitation(
            AdvocateIdentity(
                id=canonical, email=canonical, name=name.strip(),
                enrolment=enrolment.strip(), practice=practice.strip(),
                firm_id=firm_id.strip()),
            issued_by, at or utcnow())

    c.invite = invite
    c.directory = directory
    c.outbox = outbox

    def sign_in(advocate_id: str = "adv_demo", *, password: str = password,
                fresh: bool = False):
        """Enrol if new, then authenticate. Returns the client used.

        `fresh=True` returns a SEPARATE client, so a test can hold two
        advocates at once -- which E-010 needs: the whole point is that a
        stranger asking about someone else's matter learns nothing.
        """
        if not (tmp_path / "advocates" / f"{advocate_id}.nm").exists():
            directory.enrol(Enrolment(
                identity=AdvocateIdentity(
                    id=advocate_id, name=f"Advocate {advocate_id}",
                    enrolment=f"AP/{abs(hash(advocate_id)) % 9999:04d}/2010",
                    practice="Hyderabad", firm_id=f"firm_{advocate_id}"),
                credential=enrol(password)))
        target = as_a_browser(TestClient(create_app(application))) if fresh else c
        r = target.post("/api/login",
                        json={"advocate_id": advocate_id, "password": password})
        assert r.status_code == 200, r.text
        return target

    c.sign_in = sign_in
    sign_in()
    return c


@pytest.fixture
def served(tmp_path, monkeypatch):
    """THE SERVED APPLICATION on a throwaway store with scripted models, the owner signed in (tests/served_application.py).

    Declared here once, so a test asks for it by name and imports nothing to get it (plan AN.57, 57e; D266): about ninety test
    files used to import it from tests/test_core_served.py, each one then flagged by the lint as redefining what it imported.
    The support module is read only when a test asks, so a fault in the application cannot stop unrelated tests from being
    collected. A test file that declares its own `served` keeps its own.
    """
    from tests.served_application import application

    yield from application(tmp_path, monkeypatch)
