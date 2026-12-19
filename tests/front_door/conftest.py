"""NM whole, inside a test: the front door, the matter store's stand-in, and a worker with the scripted model."""
import threading
import tempfile
import time
from types import SimpleNamespace
from pathlib import Path

import pytest

from nm import matter_store
from nm.checks import Checks
from nm.engine import Engine
from nm.front_door import accounts
from nm.front_door.door import Parts
from nm.front_door.server import build
from nm.shared.locking import Key
from nm.shared.protected_position import Positions
from nm.turn_runner import GoOn
from nm.turn_runner.loop import Loop
from nm.turn_runner.runner import Runner
from nm.web_page import public
from nm.web_server import serving
from standins import matter_store as standin_store
from standins.gateway import Scripted, pretend
from standins.library import LibraryStandIn
from standins.web_server import add_the_pretend_page, sign_in_page


class Whole:
    """`model` answers the lead. Without `working`, no worker runs, and a turn stays in line."""

    def __init__(self, pg_stores, address: str, script=pretend, *, working=True, mail=None, password_only=False,
                 claims=lambda: public.INVENTED_DEMONSTRATION, anyone=True, protected_private=True, standing_edition=None):
        self.stopping = threading.Event()
        key = Key.new()
        self._protected_folder = tempfile.TemporaryDirectory(prefix="nm-protected-")
        self.positions = Positions.make(Path(self._protected_folder.name) / "positions.db", Key.new())
        self.positions.commit("private-fault-gate", 0, "synthetic-fixture-start", {"state": "clear"})
        self.kept = standin_store.make(key=key, positions=self.positions)
        self.store, self.model = matter_store.asked_by_card(self.kept), Scripted(script)
        self.accounts = accounts.Accounts(pg_stores.new("accounts", key), key, anyone=anyone, claims=claims, positions=self.positions)
        email_access = self.accounts.email_access(mail) if mail is not None or password_only else None
        self.app = build(Parts(store=self.store, accounts=self.accounts, who_is=self.model.who_is,
                               sign_in_pages=lambda: dict.fromkeys(("google", "microsoft"), sign_in_page), own_addresses=frozenset({address}),
                               email_access=lambda: email_access, protected_private=protected_private, standing_edition=standing_edition,
                               public_processor=lambda:self.model.identity), self.stopping)
        add_the_pretend_page(self.app)
        self.worker = threading.Thread(target=self._work, daemon=True)
        if working:
            self.worker.start()

    def _work(self):
        def guard(account, turn, hold):
            self.accounts.allowance.guard(account, self.store.earning_origin(account=account, turn=turn)["unit"], hold)
        def settle_checked(account, turn, entry):
            self.accounts.allowance.complete_checked(account, self.store.earning_origin(account=account, turn=turn)["unit"], entry)
        engine = Engine(self.store, self.model, LibraryStandIn(self.store), Checks(self.store), GoOn(self.store),
                        before_model=guard, finish_work=settle_checked)
        Loop(Runner(self.store, engine).next_work, say=lambda _: None).run(self.stopping)

    def stop(self):
        self.stopping.set()
        self.kept.stop_waiting()
        if self.worker.is_alive():
            self.worker.join(10)
        self.kept.close()
        self.accounts.close()
        self.positions.close()
        self._protected_folder.cleanup()


@pytest.fixture
def whole(pg_stores):
    """Makes one: `whole(address, script, working=...)`."""
    made = []

    def make(*given, **named):
        made.append(Whole(pg_stores, *given, **named))
        return made[-1]
    yield make
    for one in made:
        one.stop()


@pytest.fixture
def served(whole):
    """The same, on an address of this computer that a browser can open."""
    servers = []

    def serve(script=pretend, **named):
        import socket
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        address = f"http://127.0.0.1:{port}"
        one = whole(address, script, **named)
        server = serving(one.app, port)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.01)
        servers.append((one, server, thread))
        return SimpleNamespace(address=address, nm=one)
    yield serve
    for one, server, thread in servers:
        one.stopping.set()
        one.kept.stop_waiting()
        server.should_exit = True
        thread.join(10)
