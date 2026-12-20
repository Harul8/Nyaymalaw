"""NM's code keeps NM's rules, and the check that says so finds each way of breaking them."""
import pytest

from tools import code_rules


def test_nm_s_own_code_keeps_the_rules():
    assert code_rules.problems_in(code_rules.ROOT / "nm") == []


BROKEN = {
    "hides an error": ("nm/engine/lead.py", "try:\n    go()\nexcept ValueError:\n    pass"),
    "hides it behind an answer": ("nm/engine/lead.py", "def f():\n    try:\n        go()\n    except ValueError:\n        return None"),
    "only prints it": ("nm/engine/lead.py", "try:\n    go()\nexcept Exception as e:\n    print(e)"),
    "catches everything": ("nm/engine/lead.py", "try:\n    go()\nexcept:\n    raise"),
    "leaves a finally": ("nm/engine/lead.py", "def f():\n    try:\n        go()\n    finally:\n        return 1"),
    "suppress": ("nm/engine/lead.py", "import contextlib\nwith contextlib.suppress(ValueError):\n    go()"),
    "suppress by name": ("nm/engine/lead.py", "from contextlib import suppress"),
    "gathers errors": ("nm/engine/lead.py", "gather(a, b, return_exceptions=True)"),
    "httpx": ("nm/engine/lead.py", "import httpx"),
    "http.client": ("nm/authority/library.py", "from http import client"),
    "urllib": ("nm/authority/library.py", "from urllib.request import urlopen"),
    "the provider's own package": ("nm/engine/lead.py", "from openai import OpenAI"),
    "asyncio": ("nm/engine/lead.py", "import asyncio\nasyncio.open_connection('example.com', 443)"),
    "another program": ("nm/engine/lead.py", "import subprocess"),
    "os.system": ("nm/engine/lead.py", "import os\nos.system('curl example.com')"),
    "the computer's clock": ("nm/engine/lead.py", "from datetime import datetime\nthen = datetime.now()"),
    "today": ("nm/engine/lead.py", "import datetime\nthen = datetime.date.today()"),
    "the archive": ("nm/engine/lead.py", "from Archived.nm.engine import checks"),
    "a stand-in": ("nm/engine/lead.py", "from standins import model"),
    "a name worked out": ("nm/engine/lead.py", "import importlib"),
    "eval": ("nm/engine/lead.py", "eval('1')"),
    "another part's inside": ("nm/engine/lead.py", "from nm.front_door.headers import Headers"),
    "another part's inside, by a near name": ("nm/engine/lead.py", "from ..front_door import headers"),
    "shared uses a part": ("nm/shared/cards.py", "from nm.records import record_failure"),
    "paper rendering outside P9": ("nm/engine/lead.py", "import pypdfium2"),
    "a second PostgreSQL driver": ("nm/front_door/accounts.py", "import psycopg"),
    "another part imports the PostgreSQL adapter": ("nm/engine/lead.py", "from nm.shared.postgres import Target"),
    "a second place for databases": ("nm/engine/lead.py", "import sqlite3"),
    "the store opens one itself": ("nm/matter_store/store.py", "import sqlite3\nsqlite3.connect('x')"),
    "another part opens the matters file": ("nm/records/book.py", "Database(folder / 'matters.db', SHAPE)"),
    "locking of its own": ("nm/engine/lead.py", "from cryptography.fernet import Fernet"),
    "a part uses a program": ("nm/engine/lead.py", "from nm.worker import work"),
    "write turns turned off": ("nm/front_door/accounts.py", "store._database.write_turns = False"),
    "write turns turned off by name": ("nm/worker.py", "setattr(database, 'write_turns', False)"),
    "a second advisory lock": ("nm/matter_store/turns.py", "db.execute('SELECT pg_advisory_xact_lock(1)')"),
}


@pytest.mark.parametrize("name, code", BROKEN.values(), ids=BROKEN)
def test_each_way_of_breaking_a_rule_is_found(name, code):
    assert code_rules.problems(name, code)


KEPT = {
    "records it": ("nm/engine/lead.py", "from nm.records import record_failure\ntry:\n    go()\nexcept ValueError as e:\n    record_failure(e, part='engine')"),
    "passes it on": ("nm/engine/lead.py", "from nm.shared.failures import Failure\ntry:\n    go()\nexcept ValueError as e:\n    raise Failure('store.busy') from e"),
    "the gateway connects": ("nm/gateway/provider.py", "import httpx"),
    "another part's card": ("nm/engine/lead.py", "from nm.turn_runner.cards import H49"),
    "its own inside": ("nm/front_door/server.py", "from nm.front_door.headers import Headers"),
    "a program uses a part": ("nm/worker.py", "from nm.turn_runner.loop import Loop"),
}


@pytest.mark.parametrize("name, code", KEPT.values(), ids=KEPT)
def test_code_that_keeps_the_rules_is_left_alone(name, code):
    assert code_rules.problems(name, code) == []
