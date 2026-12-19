"""Two-process S40 rehearsal only, supplied with disposable target authority over stdin."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import sys
from contextlib import ExitStack, closing
from pathlib import Path

from nm import matter_store, program, records, web_page
from nm.checks import Checks
from nm.engine import Engine
from nm.front_door import accounts
from nm.front_door.door import Parts
from nm.front_door.server import build
from nm.gateway.cards import PROVIDERS
from nm.installation import KEY, REHEARSAL_SHAPES, open_rehearsal_positions
from nm.records.book import Book
from nm.records.journal import Journal
from nm.shared import clock, locking, rehearsal
from nm.shared.failures import Failure
from nm.shared.postgres import Target
from nm.turn_runner import GoOn
from nm.turn_runner.loop import Loop
from nm.turn_runner.runner import Runner
from nm.web_server import _serve
from standins.gateway import Scripted
from standins.library import LibraryStandIn
from standins.web_server import add_the_pretend_page, sign_in_page
from standins.worker import ONE_CALL_TAKES_SECONDS


def event_witness(row):
    digest = hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return [row["event"], row["edge"], row["at"], digest]


def observe_recovery(book, role, busy_step):
    """Test-only evidence of the exact authenticated emergency rows before replay."""
    append = book._set_one_apart

    def capture(journal, line, failure):
        append(journal, line, failure)
        durable = Journal(journal.path)
        durable.read(clock.now())
        assert not durable.partial and len(durable.rows) > len(journal.rows)
        for row in durable.rows[len(journal.rows):]:
            records.say(role, "H34 emergency witness " + json.dumps(event_witness(row)))

    book._set_one_apart = capture
    if busy_step:
        assert busy_step in ("run", "H2 send") and role == "web server"
        write = book._database.write
        record = book._write

        def once(*args, **kwargs):
            book._database.write = write
            raise Failure("store.busy")

        def during_step(table, fields, *, generated=False):
            # Exhaust one complete local write at the selected startup or
            # active-service boundary. The next actual write uses PostgreSQL.
            with book._lock:
                if table == "event" and fields["step"] == busy_step and fields["edge"] == "start":
                    book._write = record
                    book._database.write = once
                return record(table, fields, generated=generated)

        book._write = during_step


def offline(event, args):
    if event in ("socket.connect", "socket.bind") and isinstance(args[1], tuple):
        host, port = args[1][:2]
        if not ipaddress.ip_address(host).is_loopback or port == 8000:
            raise PermissionError("Only the disposable loopback rehearsal is permitted.")
    elif event == "socket.getaddrinfo" and args[0] not in ("127.0.0.1", "localhost", "::1", None, ""):
        raise PermissionError("Only the disposable loopback rehearsal is permitted.")


def run():
    sys.addaudithook(offline)
    configuration = json.loads(sys.stdin.readline(16384))
    role = configuration["role"]
    if role not in ("web server", "worker"):
        raise Failure("handover.refused")
    actual_build = rehearsal.build_id()
    if actual_build != configuration["build"] or rehearsal.compatible(REHEARSAL_SHAPES) != configuration["compatible"]:
        raise Failure("store.version_mismatch", kind="TargetBuild")
    rehearsal.settle(actual_build)
    root = Path(configuration["root"]).resolve(strict=True)
    if root != Path(sys.argv[sys.argv.index("--data") + 1]).resolve(strict=True):
        raise Failure("handover.refused")
    address = f"http://127.0.0.1:{sys.argv[sys.argv.index('--port') + 1]}"
    key = locking.find(root / KEY)

    def target(area):
        return Target(configuration["port"], configuration["database"], area, configuration["secrets"][area])

    # All needed stores are authenticated and inspected before the run can record
    # startup or claim any work. Test wiring supplies only synthetic gateway and law.
    with ExitStack() as stack:
        positions = stack.enter_context(closing(open_rehearsal_positions(root)))
        kept = stack.enter_context(closing(matter_store.MatterStore.on_target(target("matters"), key, positions=positions)))
        store = matter_store.asked_by_card(kept)
        book = stack.enter_context(closing(Book.on_target(role, target("records"), root, positions=positions, restored=True)))
        observe_recovery(book, role, configuration.get("busy_step"))
        # Closure replay must see this actual P12 before either front door or worker starts.
        records._book = book
        access = stack.enter_context(closing(accounts.Accounts.on_target(target("accounts"), key, anyone=True,
                         claims=lambda: web_page.Claims(scripted_model=True, joining_open=True, sign_in_mode="scripted"),
                         positions=positions)))

        def open_book(_role, _root):
            records._book = book

        records.open_book = open_book

        def work(stopping):
            program.when_asked_to_stop(stopping, kept.stop_waiting)
            gateway = Scripted(takes=ONE_CALL_TAKES_SECONDS)
            if role == "worker":
                def guard(account, turn, hold):
                    if hold is None or store.renew(account=account, turn=turn, hold=hold, seconds=120)["held"] != "yes":
                        raise Failure("access.not_yours", kind="WorkerChanged")
                    access.allowance.guard(account, store.earning_origin(account=account, turn=turn)["unit"], hold)
                def settle_checked(account, turn, entry):
                    access.allowance.complete_checked(account, store.earning_origin(account=account, turn=turn)["unit"], entry)
                access.allowance.reconcile_checked(store.earning_witness)
                engine = Engine(store, gateway, LibraryStandIn(store), Checks(store), GoOn(store),
                                before_model=guard, finish_work=settle_checked,
                                issue_exclusion=lambda account: locking.issue_exclusion(key, account))
                from nm.worker import maintain
                Loop(Runner(store, engine, before_work=guard).next_work, say=lambda words: records.say(role, words),
                     watch=lambda: maintain(store, access)).run(stopping)
            else:
                app = build(Parts(store=store, accounts=access, who_is=gateway.who_is,
                                  sign_in_pages=lambda: dict.fromkeys(PROVIDERS, sign_in_page),
                                  own_addresses=frozenset({address})), stopping)
                add_the_pretend_page(app)
                _serve(app, stopping)

        records.say(role, f"Target rehearsal pid={os.getpid()} database={configuration['database']} build={actual_build}")
        return program.run(role, work)


if __name__ == "__main__":
    try:
        sys.exit(run())
    except Failure as error:
        # Never print manifest contents, credentials or a raw database exception.
        records.say("target rehearsal", error.code)
        program.tell_recovery(error, "target rehearsal")
        sys.exit(1)
