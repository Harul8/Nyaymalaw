"""Compose the served application with the existing authenticated, sealed adapters."""
from __future__ import annotations
import os
import re
import sys
import tempfile
import threading
from collections.abc import Mapping
from contextlib import contextmanager
from pathlib import Path
from types import MappingProxyType
from nm.arrive.admin_access import Level, roster_from
from nm.arrive.admin_directory import AdminFileDirectory
from nm.arrive.admin_checks import AdminChecks
from nm.arrive.admin_library import AdminLibrary
from nm.arrive.admin_port import (UNWRITTEN_LOG_LINES, AdminAccountsPort, AdminChecksPort, AdminDirectoryPort, AdminLibraryPort,
                                  AdminRecordPort, AdminStagingPort, AdminTurnsPort, AdminUsagePort)
from nm.arrive.admin_staging import AdminStaging
from nm.arrive.admin_turns import AdminTurns
from nm.arrive.admin_usage import AdminUsage
from nm.arrive.advocate_contracts import utcnow
from nm.arrive.directory_port import DirectoryPort
from nm.arrive.mail_outbox import FileOutbox
from nm.arrive.mail_port import MailPort
from nm.arrive.store_admin import FileAdminRecord
from nm.arrive.store_directory import FileDirectory
from nm.arrive.store_turn_events import FileTurnEvents
from nm.arrive.store_usage import FileUsage
from nm.arrive.turn_event_port import TurnEventPort, TurnRecordSweepPort
from nm.arrive.usage_port import AllowanceUsedUp, UsagePort, UsageRefused, UsageSweepPort
from nm.shared.deployment_contracts import shares_value_with
from nm.shared.egress_contracts import DataClass, EgressRefused, Gatekeeper, Sink
from nm.shared.egress_log_store import EgressLog, keep_days_from
from nm.shared.names_contracts import discard
from nm.shared.storage_errors_port import StoredObjectUnreadable
from nm.shared.egress_policy import (CONTROLLED_LOCAL_PROCESSORS, INDEX_PROCESSOR, LOCAL_BASIS, OUTBOX_PROCESSOR,
                                     STORAGE_PROCESSOR, egress_policy)
from nm.shared.model_config import DEFAULT_TURN_MODEL, KNOWN_TURN_MODELS, load, load_dotenv
from nm.shared.model_metered import MeteredModel
from nm.shared.model_openai_adapter import OpenAIModelAdapter
from nm.shared.model_policed import PolicedModel
from nm.shared.model_port import USAGE_LIMIT_MESSAGE, ModelPort, ProviderUnavailable, Tier
from nm.shared.model_traced import TracedModel
from nm.shared.policed_port_adapter import PolicedPort
from nm.shared.source_layout import browser_assets
from nm.shared.store_file_store import FileMatterStore
from nm.shared.store_port import StorePort
from nm.shared.turn_attempt_port import TurnAttemptPort, TurnAttemptSweepPort
from nm.shared.turn_attempt_store import FileTurnAttempts
from nm.core_engine.retrieval import HybridSearcher, SearchPort, SearchUnavailable
from nm.core_engine.citations import CaseIdentityIndex
from nm.app.activity import Activity
from nm.app.step_jobs import AT_ONCE, PER_ADVOCATE, StepJobs, count_from, wait_from
from nm.app.turn_progress import TurnProgress

ROOT = Path(__file__).resolve().parents[2]
_CREDENTIAL_NAME = re.compile(r'KEY|SECRET|TOKEN|PASSWORD|CREDENTIAL', re.I)
_SEAL = 'NM_MATTER_KEY'
_DEFAULT_SEARCH = object()
#: Each account's usage of the paid AI service, beside the turn attempts (plan AN.17).
USAGE_FILE = 'usage.sqlite'
#: What the Admin area did and who just confirmed their password (plan AN.46, piece 46g).
ADMIN_FILE = 'admin.sqlite'
#: One content-free line per finished turn (plan AN.46, piece 46h; owner decision D120).
TURN_EVENTS_FILE = 'turn-events.sqlite'


def storage_root(settings: Mapping[str, str], root: Path) -> Path:
    """Where this installation keeps its records: NM_MATTER_STORE, or .nm under its root. One rule,
    read by the application and by an operator command that needs one store and not the rest."""
    return Path(settings.get('NM_MATTER_STORE') or Path(root) / '.nm')

#: The recipient an outgoing-data line names, as the gate writes it (nm/shared/egress_contracts.py, audit_line).
_RECIPIENT = re.compile(r'(?:^| )processor=(\S+)')

#: Plan AN.52 (52a, D207; the review's F-11): the three things readiness says of a capability. 'Not checked' is its own state:
#: a capability nobody tried is never 'ready'.
READY, NOT_READY, NOT_CHECKED = 'ready', 'not ready', 'not checked'
#: How many saved matters the store's check opens at most, smallest first: enough that one damaged file does not speak for the
#: store, few enough that the check stays cheap on a store of thousands.
STORE_PROBES = 3
#: What the malware scanner is asked about: harmless bytes, so anything but 'clear' is the scanner's own state.
SCANNER_PROBE = b'Nyaymalaw readiness probe: harmless text.'


def not_ready(measured: Mapping[str, Mapping[str, str]]) -> tuple[str, ...]:
    """The capabilities a readiness answer names as not ready, in its order."""
    return tuple(name for name, entry in measured.items() if entry['state'] == NOT_READY)


def log_root(settings: Mapping[str, str], root: Path) -> Path:
    """Where the outgoing-data log is kept: NM_EGRESS_LOG_DIR, or .nm under the root (plan AN.52, 52e, D211). It was .nm under the
    code whatever the store's setting said, so a hosted server kept a year's record of processing in the folder a deployment
    replaces."""
    return Path(settings.get('NM_EGRESS_LOG_DIR') or Path(root) / '.nm')


class KeyFileRefused(RuntimeError):
    """The installation secret is named in a way NM will not guess at (plan AN.52, 52e): a key file that cannot be read or is
    empty, or the secret named in two places. NM makes a key only at its default place, for a store that is beside it."""


def installation_secret(settings: Mapping[str, str], root: Path) -> tuple[str, Path | None]:
    """The secret that seals the store, and the file it is kept in where it is in one (plan AN.52, 52e, D211; the review's F-15).

    THREE WAYS, AND NEVER TWO AT ONCE. NM_MATTER_KEY holds it as a setting (no file). NM_MATTER_KEY_FILE names a file that holds
    it, so that it can be kept apart from the code and from the data and its backups; that file is read and never written. With
    neither, NM makes one once in .nm under its root, as it always has.

    A NAMED FILE THAT IS NOT THERE REFUSES. Making a key at a path somebody mistyped would start a second, empty-looking
    installation over a store whose every matter is sealed under another secret, and the first save would add matters under the
    new one."""
    named = (settings.get('NM_MATTER_KEY_FILE') or '').strip()
    if not named:
        return (settings['NM_MATTER_KEY'], None) if settings.get('NM_MATTER_KEY') else (
            _ensure_local_key(root), Path(root) / '.nm' / 'matter.key')
    if settings.get('NM_MATTER_KEY'):
        raise KeyFileRefused('NM_MATTER_KEY and NM_MATTER_KEY_FILE are both set. Name the secret in one place: NM does not '
                             'choose between them, since the one not chosen may be the one the store is sealed under.')
    try:
        secret = Path(named).read_text(encoding='utf8').strip()
    except (OSError, UnicodeError) as exc:
        raise KeyFileRefused(f'NM_MATTER_KEY_FILE names {named}, which could not be read ({type(exc).__name__}). Put the '
                             'installation secret there. NM makes no key at a named path: one made at a mistyped path would '
                             'not open the store.') from exc
    if not secret:
        raise KeyFileRefused(f'NM_MATTER_KEY_FILE names {named}, which is empty. Put the installation secret there.')
    return secret, Path(named)


def build_model(config):
    provider = config.for_tier(Tier.ROUTINE).provider
    if provider == 'openai':
        return OpenAIModelAdapter(config)
    if provider == 'anthropic':
        from nm.shared.model_anthropic_adapter import AnthropicModelAdapter
        return AnthropicModelAdapter(config)
    raise ValueError('Scripted evaluation requires an explicitly injected model adapter.')

class Application:
    def __init__(self, *, root: Path | None = None, model: ModelPort | None = None,
                 store=None, directory=None, mail=None, legal_search=_DEFAULT_SEARCH,
                 environment: Mapping[str, str] | None = None,
                 audit_root: Path | None = None, steps: str | None = None):
        """steps (plan AN.48, 48f4): where this process stands to the steps - "inside" (it works them, as always), "web" (a web
        server whose steps the step worker works) or "worker" (that worker); None: as NM_STEP_WORKER says ("separate": web)."""
        if environment is None:
            load_dotenv(ROOT / '.env')
        settings = MappingProxyType(dict(os.environ if environment is None else environment))
        self.environment = settings
        # Plan AN.52 (52c1, D209): the one ledger of the work going on in this process - what a stop must not cut off, and how
        # long the process has had nothing to do. Every owner of long work below holds its kind in it.
        self.activity = Activity()
        self.root = root or ROOT
        self.audit_root = Path(audit_root) if audit_root is not None else log_root(settings, self.root)
        # The outgoing-data log (plan AN.48, D169): one file a day in the audit root, kept a year; swept by the processes that
        # serve (nm/app/main.py, nm/app/step_worker.py), never by building an application.
        self.egress_log = EgressLog(self.audit_root, keep_days=keep_days_from(settings.get('NM_EGRESS_LOG_KEEP_DAYS')))
        self.config = load(dict(settings))
        key, self._key_file = installation_secret(settings, self.root)
        _refuse_a_shared_seal(key, settings)
        self._gate = Gatekeeper(policy=egress_policy(self.root), audit=self._egress_audit)
        storage = self._storage = storage_root(settings, self.root)
        # Plan AN.53 (53e, D220): where a line the outgoing-data log could not take is counted - in the store, since the log's
        # own folder is the one that failed - one time and nothing else a line, for the Admin diagnostics.
        self._log_unwritten, self._log_failure_said = Path(storage) / UNWRITTEN_LOG_LINES, False
        raw_store = store or FileMatterStore(storage, key=key)
        self.store = PolicedPort(inner=_SavesHeld(raw_store, self.activity),
            gate=self._gate, port=StorePort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR)
        # An advocate's documents (owner decisions, 15 Oct 2026): checked by ClamAV,
        # read on this installation, sealed under the advocate's own key.
        self.documents = _document_desk(raw_store, storage, self._gate, settings, self.activity)
        attempts = _DeferredAdapter(lambda: FileTurnAttempts(storage / 'turn-attempts.sqlite'))
        self.turn_attempts = PolicedPort(inner=attempts,
            gate=self._gate, port=TurnAttemptPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        # Their retention (plan AN.53, D241: 90 days after the turn ended), through a narrow port only the daily sweep is given.
        self.turn_attempt_sweep = PolicedPort(inner=attempts,
            gate=self._gate, port=TurnAttemptSweepPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        # Each account's usage of the paid AI service and the allowance it draws on (owner decision
        # O24, plan AN.17): content-free, beside the turn attempts.
        usage = _DeferredAdapter(lambda: FileUsage(storage / USAGE_FILE))
        self.usage = PolicedPort(inner=usage,
            gate=self._gate, port=UsagePort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        # Its retention (plan AN.53, 53h4h, D241: eight years, what goes carried), through a narrow port only the daily sweep is
        # given.
        self.usage_sweep = PolicedPort(inner=usage,
            gate=self._gate, port=UsageSweepPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        # One content-free line when each turn ends (plan AN.46, piece 46h; owner decision D120), in a sidecar of its own.
        turn_record = _DeferredAdapter(lambda: FileTurnEvents(storage / TURN_EVENTS_FILE))
        self.turn_events = PolicedPort(inner=turn_record,
            gate=self._gate, port=TurnEventPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        # Its retention (plan AN.53, D241: two years), through a narrow port of its own that only the daily sweep is given.
        self.turn_record_sweep = PolicedPort(inner=turn_record,
            gate=self._gate, port=TurnRecordSweepPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        self.directory = PolicedPort(inner=directory or FileDirectory(storage, key=key),
            gate=self._gate, port=DirectoryPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL, DataClass.RESTRICTED))
        # The Admin area (plan AN.46, D117-D119, D126): who the settings name as admins, and three narrow ports of its own that only
        # the Admin routes are given - the sign-in edge's directory port still cannot list accounts (A1).
        self.admin_roster = roster_from(settings)
        self.admin_directory = PolicedPort(inner=_DeferredAdapter(lambda: AdminFileDirectory(storage, key=key)),
            gate=self._gate, port=AdminDirectoryPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL, DataClass.RESTRICTED))
        # What an admin may change about an account itself (D116, D121): the same directory files, through a port that can only suspend
        # an account and end its sessions.
        self.admin_accounts = PolicedPort(inner=_DeferredAdapter(lambda: AdminFileDirectory(storage, key=key)),
            gate=self._gate, port=AdminAccountsPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL, DataClass.RESTRICTED))
        self.admin_usage = PolicedPort(inner=AdminUsage(storage / USAGE_FILE),
            gate=self._gate, port=AdminUsagePort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        self.admin_turns = PolicedPort(inner=AdminTurns(storage / TURN_EVENTS_FILE),
            gate=self._gate, port=AdminTurnsPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        checks = AdminChecks(storage=storage, root=self.root, settings=settings)
        self.admin_checks = PolicedPort(inner=checks,
            gate=self._gate, port=AdminChecksPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        # What the held law holds, described (plan AN.46, piece 46l): read from the store's own records and catalogue, never opened.
        library = AdminLibrary(checks=checks, root=self.root, corpus_dir=checks.corpus)
        # What the public pages say NM holds (plan AN.56, piece 56a; D258): the same reader's public summary, law's descriptions only.
        self.held_law = library.held
        self.admin_library = PolicedPort(inner=library,
            gate=self._gate, port=AdminLibraryPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        # Acts an admin has staged for the library (plan AN.46, pieces 46m and 46o): in a folder of their own, read free, never appended here.
        self.admin_staging = PolicedPort(inner=AdminStaging(storage / 'admin-staging', root=self.root, held=library.held_act_ids),
            gate=self._gate, port=AdminStagingPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        self.admin_record = PolicedPort(inner=_DeferredAdapter(lambda: FileAdminRecord(storage / ADMIN_FILE)),
            gate=self._gate, port=AdminRecordPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        # Account mail through the gate that admits its sender: NM's own for the outbox, the owner's Gmail exception's (D168).
        mail_adapter, processor, mail_gate = ((mail, OUTBOX_PROCESSOR, self._gate) if mail is not None else
                                              build_mail(settings, storage, key, self._gate))
        self.mail = PolicedPort(inner=mail_adapter, gate=mail_gate, port=MailPort,
            sink=Sink.MAIL, processor_id=processor,
            data_classes=(DataClass.OPERATIONAL, DataClass.RESTRICTED))
        self._model_adapter = model if model is not None else build_model(self.config)
        budget_path = settings.get('NM_EVAL_BUDGET_FILE')
        if budget_path:
            if not isinstance(self._model_adapter, OpenAIModelAdapter):
                raise ValueError('A live evaluation budget requires the OpenAI adapter.')
            from nm.shared.model_call_budget import SessionCallBudget
            # Every model a turn may be written on - and so reviewed on (D294) - may run in a bounded session too (plan AN.33, D23).
            models = tuple(dict.fromkeys([*(c.model for tier, c in self.config.tiers.items() if tier is not Tier.EMBED),
                                          *sorted(KNOWN_TURN_MODELS)]))
            self._model_adapter = self._model_adapter.with_call_budget(SessionCallBudget(
                Path(budget_path), settings.get('NM_EVAL_MAX_USD', '25'), models=models))
        # Configuration is not corpus readiness; models and indices load on demand.
        # Explicit None supports isolated flows without making provider-specific choices.
        search = (HybridSearcher.local(root=self.root,
            corpus_dir=settings.get('NM_CORPUS_DIR')) if legal_search is _DEFAULT_SEARCH else legal_search)
        # The held-law index is a destination too: each query carries the advocate's words.
        # In this process, but policed like every other destination (open items round, 16 Oct 2026).
        self.legal_search = None if search is None else PolicedPort(inner=search, gate=self._gate,
            port=SearchPort, sink=Sink.INDEX, processor_id=INDEX_PROCESSOR,
            data_classes=(DataClass.CLIENT_MATTER,))
        self.case_index = _DeferredAdapter(lambda: CaseIdentityIndex.local(self.root))
        # Plan AN.48 (48f4, D167): where this process stands to the steps, and, where they run in a worker process of their own,
        # what it shares with the other (sealed under the installation's key, as conversations are).
        from nm.app import step_worker
        self.steps_mode = steps if steps in step_worker.MODES else step_worker.mode_from(settings.get('NM_STEP_WORKER'))
        self.step_share = None
        if self.steps_mode != 'inside':
            from nm.shared.step_share_port import StepSharePort
            from nm.shared.step_share_store import FileStepShare
            from nm.shared.store_file_store import _Cipher
            self.step_share = PolicedPort(inner=_DeferredAdapter(lambda: FileStepShare(storage / 'step-share.sqlite', _Cipher(key))),
                gate=self._gate, port=StepSharePort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
                data_classes=(DataClass.CLIENT_MATTER, DataClass.OPERATIONAL))
        # What each running turn is doing, for its own advocate (memory only; 48f4: the worker's, told to the web server).
        self.turn_progress = (TurnProgress() if self.steps_mode == 'inside' else
                              step_worker.SharedProgress(self.step_share) if self.steps_mode == 'web' else
                              step_worker.MirroredProgress(self.step_share))
        # Plan AN.48 (48f1, D167): the steps this server works on its own step threads, and how long a request waits for one;
        # 48f2: how many work at once, and for one advocate - each step that waits for a place told its place in its progress.
        # 48f4: a web server hands them to the worker and waits for them the same while.
        wait = wait_from(settings.get('NM_STEP_WAIT_SECONDS'))
        self.step_jobs = (step_worker.RemoteSteps(self.step_share, wait_seconds=wait) if self.steps_mode == 'web' else
                          StepJobs(wait_seconds=wait, at_once=count_from(settings.get('NM_STEPS_AT_ONCE'), AT_ONCE),
                                   per_advocate=count_from(settings.get('NM_STEPS_PER_ADVOCATE'), PER_ADVOCATE)))
        self.step_jobs.placed = lambda advocate_id, turn_id, ahead: self.turn_progress.report(
            advocate_id, turn_id, 'queued', {'ahead': ahead})
        # A step that waited and was then refused as it began, before its run said anything, says working no longer.
        self.step_jobs.settled = lambda advocate_id, turn_id: self.turn_progress.end(advocate_id, turn_id, 'stopped')
        # 48f3: what each step is, kept content-free beside the turn attempts, so that the next start takes up what this run left.
        from nm.shared.step_record_port import StepRecordPort, StepRecordSweepPort
        from nm.shared.step_record_store import FileStepRecords
        records = _DeferredAdapter(lambda: FileStepRecords(storage / 'step-records.sqlite'))
        self.step_records = PolicedPort(inner=records,
            gate=self._gate, port=StepRecordPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        # Their retention (plan AN.53, D241: 90 days), through a narrow port only the daily sweep is given.
        self.step_record_sweep = PolicedPort(inner=records,
            gate=self._gate, port=StepRecordSweepPort, sink=Sink.STORAGE, processor_id=STORAGE_PROCESSOR,
            data_classes=(DataClass.OPERATIONAL,))
        self.step_jobs.records = self.step_records
        # 52c1: a step waiting or working is held in the ledger in every mode - not only while a supervisor counts it (main.py).
        self.step_jobs.hold = lambda step: self.activity.move('step', step)
        # The Acts time limits may be worked out under (owner decisions, 15 Oct 2026).
        from nm.shared.held_acts import HeldActs
        self.held_acts = HeldActs(settings.get('NM_BARE_ACTS_DIR')
                                  or self.root / 'legal_database' / 'raw_data' / 'BareActs')
        # Voice notes and dictation (owner decisions, 15 Oct 2026).
        self.transcription_model = (settings.get('NM_TRANSCRIBE_MODEL') or 'gpt-transcribe').strip()
        # Live words while dictating, only for an advocate who turns them on (owner, 15 Oct 2026).
        self.live_transcription_model = (settings.get('NM_LIVE_TRANSCRIBE_MODEL') or 'gpt-live-transcribe').strip()
        # Plan R8.1 (D520 (4)): each turn of the new engine at work in this process, by advocate and turn, with the Stop it hears
        # before its next move.
        self._engine_stops: dict = {}
        self._engine_stops_lock = threading.Lock()

    def admin_level_of(self, advocate_id):
        """The Admin level of a signed-in account, or None for an advocate (AN.46; owner, 7 Nov 2026). The server's settings name the
        first admins, at either level, and cannot be changed from the page; any other account is an admin when an admin has set that
        as its user type. One answer for the page's gate, every Admin route and the user lists."""
        named = self.admin_roster.level_of(advocate_id)
        if named is not None:
            return named
        return Level.ADMIN if self.directory.user_type(advocate_id) == 'admin' else None

    def turns_of_an_earlier_run_released(self):
        """At the server's start (plan AN.41, D73): every turn the earlier run of it was working on has stopped with it, and is
        made able to continue - by itself as soon as its advocate's page is back, or by Continue. Returns how many."""
        return self.turn_attempts.release_ended("interrupted")

    def _model_for(self, advocate_id, *, session_current, page_images=False, audio_model=None, text_model=None):
        # Every call made for an advocate is metered against their account (plan AN.17), on either route.
        record = lambda call: self.usage.record(advocate_id, call)  # noqa: E731
        # What is left is asked again before every call is sent (plan AN.37, D42), not only before the work starts.
        before = lambda: self._require_allowance(advocate_id)  # noqa: E731
        if isinstance(self._model_adapter, OpenAIModelAdapter):
            from nm.app.model_permission import bind_text_model
            model = bind_text_model(self._model_adapter, directory=self.directory,
                account_id=advocate_id, config=self.config,
                session_current=session_current, audit=self._egress_audit,
                page_images=page_images, audio_model=audio_model, record=record, text_model=text_model,
                before=before)
        else:
            # Fresh tracing per request prevents parallel conversations sharing traces.
            model = PolicedModel(inner=TracedModel(inner=MeteredModel(inner=self._model_adapter, record=record,
                                                                      before=before)),
                policy=self._gate.policy, audit=self._egress_audit,
                authorize=lambda: _require_session(session_current))
        # After the permission, so an advocate who has not allowed AI sharing is told that first.
        self._require_allowance(advocate_id)
        return model

    def _require_allowance(self, advocate_id):
        """Once nothing is left, new paid work is refused (owner, O24: "Once nothing is left"): before it
        starts - a turn's first call, a reading of pages, a voice note, dictation, live dictation - and, from
        plan AN.37 (D42, D46), before each further call it would send, so a turn stops in the middle once the
        allowance runs out. Raised as the usage limit, in the owner's words of P51, so each says it as it says
        the provider's. A call already sent finishes and is charged; a saved answer reopens without coming here."""
        try:
            left = self.usage.standing(advocate_id)['left']
        except UsageRefused as exc:
            # Unknown usage is never free usage.
            raise ProviderUnavailable("This account's usage could not be checked.") from exc
        if left <= 0:
            raise AllowanceUsedUp(USAGE_LIMIT_MESSAGE)

    def document_reader(self, advocate_id, *, session_current):
        """The model that reads one advocate's scanned pages and transcribes their voice
        notes (owner decisions, 15 Oct 2026), under that advocate's current permission
        and session."""
        return self._model_for(advocate_id, session_current=session_current, page_images=True,
                               audio_model=self.transcription_model)

    def dictation_reader(self, advocate_id, *, session_current):
        """The model that transcribes one advocate's dictation; nothing else leaves."""
        return self._model_for(advocate_id, session_current=session_current,
                               audio_model=self.transcription_model)

    def live_dictation_reader(self, advocate_id, *, session_current):
        """The live speech model, for an advocate who turned live words on."""
        return self._model_for(advocate_id, session_current=session_current,
                               audio_model=self.live_transcription_model)

    def turn_running(self, advocate_id, turn_id):
        """Whether one of this advocate's turns is being worked on in this process now. Plan AN.48 (48f2): not counting the step this
        very thread works for that turn - one that waited for a place has progress saying it is working from then on, and its own
        checks against a second run of its turn (Continue, a go-ahead, Done) are about any other."""
        if self.step_jobs.running_here(advocate_id, turn_id):
            return False
        return self.turn_progress.read(advocate_id, turn_id).get('state') == 'working'

    # ------------------------------------------------------------------ the new engine (plan R8.1, D520) ---

    def engine_send(self, *, advocate_id, session_current, message, turn_id, chat_id=None, expected_version=None,
                    document_refs=(), model_choice=None, effort=None):
        """A message through the new engine (plan R8.1, D520): the papers sent with it read from the advocate's own space; every
        call of the turn on the model they chose (D294, D470), bound under their permission, metered, the allowance asked before
        each call (D520 (7)); their effort sent as each call's effort; opposing counsel where it is switched on (D502 (4)). The
        released response as the conversation saved it; nm.engine.turn.TurnPaused where the turn paused with its work kept."""
        from nm.core_engine import reasoning
        from nm.engine import counsel, turn
        documents = self._turn_documents(advocate_id, document_refs)
        written = model_choice or DEFAULT_TURN_MODEL
        effort = effort or reasoning.DEFAULT_CHOICE
        choice = (*((('model', written),) if written != DEFAULT_TURN_MODEL else ()),
                  *((('effort', effort),) if effort != reasoning.DEFAULT_CHOICE else ()))
        # Bound as its first call goes out (permission, then the allowance), so a turn refused or read back as saved binds nothing.
        model = _DeferredAdapter(lambda: self._model_for(advocate_id, session_current=session_current, text_model=written))
        with self._engine_turn(advocate_id, turn_id, 'understanding') as stop:
            return turn.send(self.store, model, search=self.legal_search, cases=self.case_index, advocate_id=advocate_id,
                             turn_id=turn_id, message=message, chat_id=chat_id, expected_version=expected_version,
                             documents=documents, choice=choice, effort=effort, session_current=session_current,
                             opposing_on=counsel.switched_on(self.environment), stopping=stop.is_set)

    def engine_continue(self, *, advocate_id, chat_id, turn_id, session_current):
        """Continue (plan R8.1, D520 (4); R4.10): the turn whose work this conversation keeps runs again from it, on the model and
        effort it was sent with."""
        from nm.core_engine import reasoning
        from nm.core_engine.conversation import ConversationRefused, chat_matter_id
        from nm.engine import counsel, turn
        try:
            matter = self.store.load_for(chat_matter_id(advocate_id, chat_id), advocate_id)
        except (OSError, ValueError) as exc:
            raise ConversationRefused('The conversation could not be loaded reliably.') from exc
        if matter is not None:
            turn.shown(matter)
        kept = turn.kept_turn(matter) if matter is not None else None
        if kept is None or kept['turn_id'] != turn_id:
            raise ConversationRefused(turn.NOTHING_TO_CONTINUE, status=404, code='nothing_to_continue')
        chosen = dict(kept['choice'])
        model = _DeferredAdapter(lambda: self._model_for(advocate_id, session_current=session_current,
                                                         text_model=chosen.get('model', DEFAULT_TURN_MODEL)))
        with self._engine_turn(advocate_id, turn_id, 'continuing') as stop:
            return turn.continue_turn(self.store, model, search=self.legal_search, cases=self.case_index,
                                      advocate_id=advocate_id, chat_id=chat_id, turn_id=turn_id,
                                      session_current=session_current,
                                      effort=chosen.get('effort', reasoning.DEFAULT_CHOICE),
                                      opposing_on=counsel.switched_on(self.environment), stopping=stop.is_set)

    def engine_stop(self, advocate_id, turn_id) -> bool:
        """Stop (plan R8.1, D520 (4)): the turn at work in this process stops before its next move, its work kept; a step that has
        only just begun hears it as it registers. False where this process holds no such turn."""
        with self._engine_stops_lock:
            stop = self._engine_stops.get((advocate_id, turn_id))
        if stop is not None:
            stop.set()
            return True
        return self.step_jobs.ask_stop(advocate_id, turn_id)

    @contextmanager
    def _engine_turn(self, advocate_id, turn_id, stage):
        """One turn of the new engine at work in this process: its Stop, and its progress - working, then finished or stopped
        (R7.1 says more). A second run of the same turn while one works is refused."""
        from nm.core_engine.conversation import ConversationRefused
        key = (advocate_id, turn_id)
        with self._engine_stops_lock:
            if key in self._engine_stops:
                raise ConversationRefused('NM is already working on this answer.', code='turn_in_progress')
            stop = self._engine_stops[key] = threading.Event()
        if self.step_jobs.stop_asked(advocate_id, turn_id):
            stop.set()
        self.turn_progress.report(advocate_id, turn_id, stage)
        ended = 'stopped'
        try:
            yield stop
            ended = 'finished'
        finally:
            with self._engine_stops_lock:
                self._engine_stops.pop(key, None)
            self.turn_progress.end(advocate_id, turn_id, ended)

    def _turn_documents(self, advocate_id, document_refs):
        """The papers sent with a message, read from the advocate's own space; refused plainly, never cut, where one cannot be
        used (documents.turn_material)."""
        if not document_refs:
            return ()
        from nm.core_engine import documents
        if self.documents is None:
            raise documents.DocumentRefused("Documents cannot be read on this installation.")
        return documents.turn_material([self.documents.load(advocate_id, ref) for ref in document_refs])

    def close_account(self, account_id, now):
        """Close a suspended account at the advocate's written request (plan AN.53, 53h7b; D241, D246), in an order each step of
        which is safe to repeat: every conversation of theirs, kept or deleted, erased as Erase now erases it, its own key first;
        then every paper in their own space - a conversation that could still name one would be theirs too, so none is kept for
        it; and only then the directory's close (53h7a), the record last. Nothing goes while NM works on one of their
        conversations, or for an account not suspended. A closure cut off part-way raises AdminChangeRefused(503) saying what
        it did; the account is kept, suspended, and the closure is made again. Returns how many of each went, and which
        conversations, for the caller to let go of what it holds of them."""
        from nm.app.documents import _REFERENCE, space
        from nm.arrive.admin_port import AdminChangeRefused, AdminUnavailable
        from nm.arrive.advocate_contracts import canonical_id
        from nm.core_engine.conversation import shown_of
        advocate = canonical_id(account_id)
        account = next((one for one in self.admin_directory.listing(now).accounts if one.id == advocate), None)
        if account is None:
            raise AdminChangeRefused(404, "There is no such account.")
        if not account.readable:
            raise AdminChangeRefused(409, "This account's record cannot be read; it is not closed.")
        if not account.suspended:
            raise AdminChangeRefused(409, "Suspend this account first; then close it.")
        try:
            matters = sorted({entry[0] for entry in self.store.saved_files_for(advocate)}
                             | {said["matter_id"] for said in self.store.deleted_for(advocate)})
            for matter_id in matters:
                try:
                    held = shown_of(self.store.load_for(matter_id, advocate))
                except (ValueError, StoredObjectUnreadable):  # damaged, or no conversation's name: nothing works on it
                    held = None
                if held is not None and self.turn_running(advocate, held["turn_id"]):
                    raise AdminChangeRefused(409, "NM is working on one of this account's conversations. Close it once that "
                                                  "turn has stopped.")
        except OSError as exc:
            raise AdminChangeRefused(503, "This account's conversations could not all be read just now, so whether NM is "
                                          "working on one cannot be known. Nothing was erased; close it again.") from exc
        erased, papers = [], {"erased": []}

        def stopped(status, why):
            """From the first erasure on, a stop is part-way: it says what went, and the audit says so too."""
            return AdminChangeRefused(status, f"The closure stopped part-way: {len(erased)} conversation(s) and "
                                              f"{len(papers['erased'])} paper(s) were erased; {why} The account is kept, "
                                              "suspended; close it again to finish.", outcome="part-way")
        for matter_id in matters:
            try:
                receipt = self.store.erase(matter_id, advocate)
            except ValueError:  # a file whose name is no conversation's: none of theirs to erase, as Erase now holds
                continue
            except OSError as exc:
                raise stopped(503, "the next conversation could not be erased just now.") from exc
            if receipt is not None:
                erased.append(matter_id)
        if self.documents is not None:
            try:
                stems = {found.group(1) for found in map(_REFERENCE.match, self.documents.texts.names(space(advocate)))
                         if found}
                papers = self.documents.erase(advocate, stems, lambda who, named: (frozenset(), 0))
            except OSError as exc:
                raise stopped(503, "their papers could not be listed or erased just now.") from exc
            if papers["left"]:
                raise stopped(503, f"{len(papers['left'])} paper(s) could not all be removed.")
        try:
            closed = self.admin_accounts.close(advocate, now)
        except AdminUnavailable as exc:
            raise stopped(503, "the account's sign-ins and record could not all be removed just now.") from exc
        except AdminChangeRefused as exc:
            raise stopped(exc.status, f"the account itself was not closed: {exc.detail}") from exc
        return {"conversations": len(erased), "papers": len(papers["erased"]), **closed, "erased": tuple(erased)}

    def browser_asset_paths(self):
        return browser_assets(root=ROOT)

    def _egress_audit(self, line):
        """One line of the outgoing-data log (D169), written before the dispatch it records is made.

        A LINE THAT CANNOT BE WRITTEN IS NEVER SILENT (plan AN.53, 53e, D220; the review's F-30): it is counted where the Admin
        diagnostics read it, by whichever process failed, and said once on this process's console.

        AND WHAT WOULD LEAVE THIS COMPUTER IS REFUSED (plan AN.53, 53e4, D236). The log is the kept record of what NM sends
        out; client material sent with no record of it is the one thing that record exists to prevent. So while a line cannot
        be written, a dispatch the gate permitted to a recipient outside this computer is refused here, before it is made, and
        goes again once the log can be written. What stays on this computer - a receiver the reviewed list holds as in-process -
        goes on: refusing it would stop sign-in and saving for a fault in a log. A line that names no recipient cannot be known
        to stay, and is refused. A dispatch the gate itself refused is left to the gate's own reason."""
        try:
            self.egress_log.write(line)
            return
        except OSError as exc:
            cause = type(exc).__name__
        if not self._log_failure_said:
            self._log_failure_said = True
            print(f"THE OUTGOING-DATA LOG COULD NOT BE WRITTEN ({cause}). Nothing is sent outside this computer until it can "
                  "be; what stays on it goes on. Each line lost is counted in the Admin diagnostics.", file=sys.stderr, flush=True)
        try:
            from nm.shared.egress_log_store import _append
            self._log_unwritten.parent.mkdir(parents=True, exist_ok=True)
            _append(self._log_unwritten, (utcnow().isoformat() + chr(10)).encode("ascii"))
        except OSError:
            pass  # the store refuses too: said above, and every other check of the diagnostics will show it
        if line.startswith('egress REFUSED '):
            return
        named = _RECIPIENT.search(line)
        if named is not None and self._stays_on_this_computer(named.group(1)):
            return
        # The recipient's name is the operator's: it is in the gate's line and the server's log, never in these words.
        raise EgressRefused('this installation did not send what was asked: the record of what is sent could not be written '
                            f'({cause}), and nothing leaves this computer without its line in that record')

    def _stays_on_this_computer(self, processor_id: str) -> bool:
        """Whether the reviewed list holds this receiver as in-process: named as one, and admitted on that basis."""
        held = self._gate.policy.find(processor_id)
        return (processor_id in CONTROLLED_LOCAL_PROCESSORS and held is not None and held.approval_id == LOCAL_BASIS)

    # ------------------------------------------------------------------ readiness ---
    #
    # READINESS IS MEASURED, NOT STATED (plan AN.52, 52a, D207; the review's F-11). `health` below answers 'ready' whatever is
    # true, and calls the held law 'configured_unverified'. Here is the one owner of the question: for each capability a cheap
    # real act, and one of three answers - ready, not ready (with why, in plain words), or not checked. It reads no advocate's
    # words into its answer and names no secret, provider or model.
    #
    # WHAT EACH ACT IS. The store: its folder takes a write, and a saved matter opens under this installation's secret. The held
    # law, each collection: its own `warm`, which opens its passages and both indexes, loads the local models, answers one
    # query and scores one pair with the reranker. The malware scanner: it is asked about harmless bytes. The outgoing-data
    # log: its folder takes a write (D236: while it does not, nothing is sent outside this computer). Account mail and the AI
    # service have no free act of their own yet and are said as NOT CHECKED - never as ready.
    #
    # WHO ASKS. The check command and the start measure (`measure=True`: the search's act loads the models, so it takes as long
    # as warming does). A health request shows what was last measured (`measure=False`) and measures nothing.

    def readiness(self, *, measure: bool = True) -> dict:
        if measure:
            self._readiness = {'the store': self._store_readiness(), **self._law_readiness(),
                               'the malware scanner': self._scanner_readiness(),
                               'the outgoing-data log': self._log_readiness(),
                               'account mail': {'state': NOT_CHECKED, 'why': 'no check of account mail is built yet: nothing '
                                                'here tries whether a message can leave'},
                               'the AI service': {'state': NOT_CHECKED, 'why': 'no free check of the AI account is built yet: '
                                                  'the first paid call is what shows it'}}
        kept = getattr(self, '_readiness', None)
        if kept is None:
            unmeasured = {'state': NOT_CHECKED, 'why': 'not measured since this process started'}
            kept = {name: dict(unmeasured) for name in ('the store', 'the held law: provision', 'the held law: judgment',
                                                         'the malware scanner', 'the outgoing-data log', 'account mail',
                                                         'the AI service')}
        return {name: dict(entry) for name, entry in kept.items()}

    def _store_readiness(self) -> dict:
        try:
            handle, probe = tempfile.mkstemp(dir=str(self._storage), prefix='readiness-', suffix='.tmp')
            os.close(handle)
            if not discard(Path(probe)):  # what it writes it must be able to remove again
                raise OSError("a file written there would not go")
        except OSError as exc:
            return {'state': NOT_READY, 'why': f"the store's folder does not take a write ({type(exc).__name__})"}
        try:
            saved = sorted(self.store.saved_files(), key=lambda entry: entry[1][1])[:STORE_PROBES]
        except OSError as exc:
            return {'state': NOT_READY, 'why': f"the store's folder could not be listed ({type(exc).__name__})"}
        if not saved:
            return {'state': READY, 'why': 'nothing is saved yet, so no saved matter was opened'}
        failed = None
        for matter_id, _signature, _saved_at in saved:
            try:
                # Opened to show that this installation's secret opens the store; nothing of it is kept or returned.
                self.store.load(matter_id)
                return {'state': READY, 'why': ''}
            except (OSError, ValueError, StoredObjectUnreadable) as exc:
                failed = type(exc).__name__
        return {'state': NOT_READY, 'why': f'none of the {len(saved)} smallest saved matters opens under this installation\'s '
                f'secret ({failed}): the secret may not be the one the store was sealed under'}

    def _law_readiness(self) -> dict:
        names = ('provision', 'judgment')
        if self.legal_search is None:
            return {f'the held law: {name}': {'state': NOT_READY, 'why': 'no search of the held law is connected'}
                    for name in names}
        collections = getattr(self.legal_search, 'collections', None)
        measured = {}
        for name in names:
            collection = collections.get(name) if isinstance(collections, Mapping) else None
            if collection is None or not callable(getattr(collection, 'warm', None)):
                measured[f'the held law: {name}'] = {'state': NOT_CHECKED, 'why': 'this search offers no check of its own'}
                continue
            try:
                collection.warm()
                measured[f'the held law: {name}'] = {'state': READY, 'why': ''}
            except (SearchUnavailable, ImportError, OSError) as exc:
                # The search's own refusal, a library that does not import, or a file that is not there: its words say which.
                measured[f'the held law: {name}'] = {'state': NOT_READY, 'why': str(exc) or type(exc).__name__}
        return measured

    def _log_readiness(self) -> dict:
        """Whether the outgoing-data log's folder takes a write (plan AN.53, D236): while it does not, nothing is sent outside
        this computer (`_egress_audit`). The act is a file made and removed in the folder, never a line in the log, which holds
        one line for each reach to a destination and nothing else."""
        folder = getattr(self.egress_log, 'folder', self.audit_root)
        try:
            Path(folder).mkdir(parents=True, exist_ok=True)
            handle, probe = tempfile.mkstemp(dir=str(folder), prefix='readiness-', suffix='.tmp')
            os.close(handle)
            if not discard(Path(probe)):
                raise OSError("a file written there would not go")
        except OSError as exc:
            return {'state': NOT_READY, 'why': f"the outgoing-data log's folder does not take a write ({type(exc).__name__}): "
                    'nothing is sent outside this computer until it does'}
        return {'state': READY, 'why': ''}

    def _scanner_readiness(self) -> dict:
        if self.documents is None:
            return {'state': NOT_READY, 'why': 'papers cannot be received on this installation: its store cannot seal them'}
        state, reason = self.documents.checker.check(SCANNER_PROBE)
        if state == 'clear':
            return {'state': READY, 'why': ''}
        return {'state': NOT_READY, 'why': reason if state == 'unavailable' else
                f'the scanner did not clear a harmless probe ({state}), so every paper would be held'}

    def kept_in_code_folder(self) -> tuple[str, ...]:
        """Which of the store, the key and the outgoing-data log this installation keeps under its code (plan AN.52, 52e, D211):
        none of them on a hosted server, where the code folder is what a deployment replaces. A key held as a setting is in no
        folder. Named, so that a start or a readiness check can say it; this decides nothing."""
        code = Path(self.root).resolve()
        kept = (('the store', self._storage), ('the key', self._key_file), ('the outgoing-data log', self.audit_root))
        return tuple(name for name, path in kept if path is not None and Path(path).resolve().is_relative_to(code))

    def health(self):
        routine = self.config.for_tier(Tier.ROUTINE)
        return {'runtime': 'ready', 'provider': routine.provider, 'model': routine.model,
                'corpus': 'configured_unverified' if self.legal_search is not None else 'not_connected',
                'brain': {'engine': 'core_engine', 'state': 'development', 'stages': [
                    'understanding', 'research_planning', 'held_retrieval',
                    'response_writing', 'authority_checks', 'independent_review', 'atomic_release']},
                'steps': self.steps_state()}

    def steps_state(self):
        """Plan AN.48 (48f6, D167): where the steps are worked, and how many wait and are at work - counts only, never whose or
        what. A web server whose steps the step worker works says whether the worker has been heard from within BEAT_LASTS."""
        if self.steps_mode == 'web':
            from nm.app import step_worker
            try:
                beats = self.step_share.workers()
            except Exception:  # noqa: BLE001 - a store that cannot be read says no worker is known to be there
                beats = []
            heard = [beat for beat in beats if beat[1] <= step_worker.BEAT_LASTS]
            return {'mode': 'separate', 'worker': 'alive' if heard else 'not heard from',
                    'waiting': sum(beat[2] for beat in heard), 'working': sum(beat[3] for beat in heard)}
        return {'mode': self.steps_mode, 'waiting': self.step_jobs.count_waiting(),
                'working': self.step_jobs.count_working()}


def _document_desk(raw_store, storage, gate, settings, activity=None):
    """None where the store cannot seal originals (insecure test ciphers, fakes)."""
    if not all(hasattr(raw_store, name) for name in ('upload_storage', 'document_storage', 'prepare_custody')):
        return None
    from nm.app.documents import DocumentDesk
    from nm.open_matter.clamav_check import ClamAVCheck
    from nm.open_matter.document_local import LocalDocumentText
    from nm.open_matter.matter_documents_port import DocumentDerivativePort
    from nm.open_matter.upload_port import UploadPort
    from nm.shared.store_file_store import EncryptionNotConfigured
    try:
        originals, texts = raw_store.upload_storage(), raw_store.document_storage()
    except EncryptionNotConfigured:
        return None
    checker = ClamAVCheck(settings.get('NM_CLAMSCAN'), settings.get('NM_CLAMAV_DATABASE'), storage / 'scan')
    # The resident engine loads at start; definitions over a day old are refreshed at start
    # and daily (owner decision, 15 Oct 2026).
    checker.warm()
    checker.keep_refreshed()
    return DocumentDesk(prepare_space=raw_store.prepare_custody,
        originals=PolicedPort(inner=originals, gate=gate, port=UploadPort, sink=Sink.STORAGE,
                              processor_id=STORAGE_PROCESSOR),
        texts=PolicedPort(inner=texts, gate=gate, port=DocumentDerivativePort, sink=Sink.STORAGE,
                          processor_id=STORAGE_PROCESSOR),
        checker=checker, reader=LocalDocumentText(), activity=activity)


class _SavesHeld:
    """The store, with each save held in the ledger while it is written (plan AN.52, 52c2, D209): a stop must not cut a save off,
    and every save of a conversation - a turn's, a title's, a steer's, a message that waits - goes through this one door. Every
    other part of the store is the store's own, unchanged."""

    def __init__(self, inner, activity):
        self._store, self._activity = inner, activity

    def commit(self, matter, *, expected_version):
        with self._activity.held('save'):
            return self._store.commit(matter, expected_version=expected_version)

    def __getattr__(self, name):
        return getattr(self._store, name)


class _DeferredAdapter:
    def __init__(self, factory):
        self.factory, self.inner = factory, None
        self._building = threading.Lock()

    def _resolve(self):
        # Callers arriving together at the first use build it once and all use the same one (plan AN.24): a
        # store built twice at once is two callers racing to make one file. A build that fails is not kept.
        if self.inner is None:
            with self._building:
                if self.inner is None:
                    self.inner = self.factory()
        return self.inner

    def __getattr__(self, name):
        return getattr(self._resolve(), name)


def _require_session(check):
    from nm.app.model_permission import ModelPermissionRefused
    if not callable(check) or not check():
        raise ModelPermissionRefused('Sign in again before continuing.')


#: The owner's exception for account mail (plan AN.48, D168, 10 Nov 2026): Gmail may carry NM's account mail - the confirmation
#: and password-reset messages, operational and restricted data - and nothing else. Recorded here, at the composition root, as the
#: OpenAI exception is (nm/app/model_permission.py): the reviewed inventory still admits no mail provider, so the gate of every
#: other route still refuses Gmail, and only the mail port's own gate (gmail_policy) admits it.
GMAIL_BASIS = 'OWNER-2026-11-10-GLOBAL-GMAIL-ACCOUNT-MAIL'


def gmail_policy():
    from nm.arrive.mail_gmail import GMAIL_PROCESSOR, MAIL_CLASSES
    from nm.shared.egress_contracts import Policy, ProcessingException, Processor
    return Policy(
        processors=(Processor(GMAIL_PROCESSOR, 'global', (Sink.MAIL,), MAIL_CLASSES, GMAIL_BASIS),),
        processing_exceptions=(ProcessingException(GMAIL_PROCESSOR, 'global', Sink.MAIL, MAIL_CLASSES, GMAIL_BASIS),))


def build_mail(settings, root, key, gate):
    """The account-mail adapter, the processor it is, and the gate that admits it.

    The sealed local outbox by default, through NM's own gate. Gmail (D168) only when NM_MAIL_PROVIDER=gmail and
    NM_MAIL_DELIVERY=enabled, through a gate of its own that admits Gmail for account mail alone (gmail_policy), writing to the
    same outgoing-data log. It signs in with a Google app password (NM_GMAIL_APP_PASSWORD_FILE) or an OAuth access token
    (NM_GMAIL_TOKEN_FILE): one of the two, each a local file read at each send. A provider named without delivery enabled
    sends nothing.
    """
    from nm.arrive.mail_gmail import GMAIL_PROCESSOR, MAIL_CLASSES, DisabledMail, GmailMail

    provider = settings.get('NM_MAIL_PROVIDER', 'local-outbox')
    delivery = settings.get('NM_MAIL_DELIVERY', 'disabled')
    if delivery not in {'disabled', 'enabled'}:
        raise ValueError('Unknown account-mail delivery setting.')
    if provider == 'local-outbox':
        if delivery == 'enabled':
            raise ValueError('A local outbox cannot enable real email delivery.')
        return FileOutbox(root, key=key), OUTBOX_PROCESSOR, gate
    if provider != 'gmail':
        raise ValueError('Unknown account-mail provider.')
    if delivery == 'disabled':
        return DisabledMail(), OUTBOX_PROCESSOR, gate
    mail_gate = Gatekeeper(policy=gmail_policy(), audit=gate.audit)
    mail_gate.permit(Sink.MAIL, GMAIL_PROCESSOR, MAIL_CLASSES)
    password, token = settings.get('NM_GMAIL_APP_PASSWORD_FILE', ''), settings.get('NM_GMAIL_TOKEN_FILE', '')
    if bool(password) == bool(token):
        raise ValueError('Gmail needs NM_GMAIL_APP_PASSWORD_FILE or NM_GMAIL_TOKEN_FILE: one of the two.')
    adapter = GmailMail(settings.get('NM_MAIL_SENDER', ''), Path(token) if token else None, mail_gate, enabled=True,
                        password_file=Path(password) if password else None)
    return adapter, GMAIL_PROCESSOR, mail_gate


class SharedSealRefused(RuntimeError):
    """The seal on client files is also being used for something else."""


def _refuse_a_shared_seal(key: str, env: Mapping[str, str] | None = None) -> None:
    """BK-21. THE SEAL ON CLIENT FILES MAY NOT BE ANY OTHER CREDENTIAL.

    `NM_MATTER_KEY` and `NM_MODEL_API_KEY` held the same `sk-proj-...` value,
    so one secret was doing two unrelated jobs. That is not untidiness. The
    OpenAI credential is rotated as a matter of routine -- it leaks, a laptop
    goes, a provider forces it -- and rotating it would have made **every
    stored matter permanently unreadable**, because the same string was sealing
    them. It has already been demonstrated at zero cost: `start.ps1` supplied a
    different key, the real one was shadowed, and the account could not be
    opened. That is the shape of a rotation, and the only difference was that
    the old value still existed.

    THE GUARD IS AT THE COMPOSITION ROOT, not in the store. A store that
    refuses this is right in the core and wrong where the application is
    assembled -- CLAIM section 8's exact failure, where forty offline tests
    passed while every served turn crashed. This runs once, where the key is
    chosen.

    THE POPULATION IS EVERY CREDENTIAL IN THE ENVIRONMENT, not
    `NM_MODEL_API_KEY`. Naming the one variable that collided would refuse
    today's mistake and none of the others -- the one-site patch this
    repository has recorded forty-seven times. The rule is that the seal is
    unique, so the comparison is against everything credential-shaped.

    AND THE COMPARISON ITSELF IS NOT MADE HERE. `deployment.shares_value_with`
    is the one owner of "do these hold the same string", and it answers by
    digest: a check that compared plaintext would hold both values beside each
    other, and P39 has to ask the same question over a candidate's secret
    sources without a second copy of the rule. WHICH NAMES COUNT AS
    CREDENTIALS stays here, because that is composition's policy about this
    environment rather than a fact about secrets.
    """
    env = os.environ if env is None else env
    if not key.strip():
        return                     # an unset key is a different defect
    population = {name: value for name, value in env.items()
                  if name != _SEAL and _CREDENTIAL_NAME.search(name)}
    population[_SEAL] = key
    shared = sorted(shares_value_with(_SEAL, population))
    if not shared:
        return
    raise SharedSealRefused(
        f"{_SEAL} holds the same value as {', '.join(shared)}. The matter key "
        f"seals client files; every other credential here is rotated as a "
        f"matter of routine, and rotating one that is also the seal makes "
        f"every stored matter permanently unreadable. Generate a new "
        f"{_SEAL}, re-key the store with it, and only then rotate the other "
        f"credential -- in that order, because rotating first destroys the "
        f"matters.")


def _ensure_local_key(root: Path) -> str:
    """A per-installation key, outside the repository, created once.

    Not a default and not a constant: a hardcoded fallback key is encryption
    theatre. This is written to a file the repo ignores, and if it cannot be
    written the store raises rather than degrading to plaintext.
    """
    import secrets

    path = Path(root) / ".nm" / "matter.key"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48), encoding="utf8")
    return path.read_text(encoding="utf8").strip()
