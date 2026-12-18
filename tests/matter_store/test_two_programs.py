"""Two programs write at once and lose nothing; a save that is cut off leaves nothing behind (docs/03_design/data.md, section 11)."""
import random
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import pytest

from nm import matter_store

ROOT = Path(__file__).resolve().parents[2]


def writer(name, folder, how_many):
    return subprocess.Popen([sys.executable, "-m", "tests.writer", name, str(folder), str(how_many)], cwd=ROOT, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def said(lines):
    """What a program said was saved. A line cut off as the program was killed says nothing."""
    return [line.split() for line in lines.split("\n")[:-1]]


def events_kept(folder):
    with closing(sqlite3.connect(folder / "records.db")) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        return {event for event, in db.execute("SELECT event FROM event")}


def test_two_programs_write_at_once_and_nothing_is_lost(folder, key):
    both = [writer("worker", folder, 150), writer("web server", folder, 150)]
    ended = [one.communicate(timeout=120) for one in both]
    assert [one.returncode for one in both] == [0, 0] and [errors for _, errors in ended] == ["", ""]
    kept, store = events_kept(folder), matter_store.open_store(folder, key)
    for name, (lines, _) in zip(("worker", "web server"), ended, strict=True):
        rows = said(lines)
        account, matter = rows[0][:2]
        entries = store.conversation(account=account, matter=matter)["entries"]
        assert [one["words"] for one in entries] == [f"Message {number} from {name}." for number in range(150)]
        assert [one["label"] for one in entries] == [row[2] for row in rows]
        assert {row[3] for row in rows} <= kept
    assert not list(folder.glob("records-emergency*"))
    store.close()


def test_a_program_killed_at_any_moment_leaves_only_whole_saves(folder, key):
    """Killed eight times, each time at another moment, while it writes as fast as it can."""
    chance = random.Random(2026)
    for _ in range(8):
        one = writer("worker", folder, 100_000)
        first = one.stdout.readline()
        time.sleep(chance.uniform(0, 0.15))
        one.kill()
        lines, _ = one.communicate(timeout=20)
        rows = said(first + lines)
        store = matter_store.open_store(folder, key)
        account, matter = rows[0][:2]
        entries = store.conversation(account=account, matter=matter)["entries"]
        # Everything it was told was saved is there. At most one more is: saved, but killed before it could say so.
        assert len(rows) <= len(entries) <= len(rows) + 1
        assert [entry["words"] for entry in entries] == [f"Message {number} from worker." for number in range(len(entries))]
        assert len(store.waiting()["turns"]) == len({turn["matter"] for turn in store.waiting()["turns"]})
        assert matter in {turn["matter"] for turn in store.waiting()["turns"]}, "a message is never without its turn"
        assert {row[3] for row in rows} <= events_kept(folder)
        store.close()


class CutOff(Exception):
    pass


@pytest.mark.parametrize("first", [True, False], ids=["a new matter", "an open matter"])
def test_a_save_cut_off_between_any_two_of_its_steps_leaves_nothing(folder, key, first, monkeypatch):
    """The same save is cut off before its first statement, then before its second, and so on, until it gets through."""
    from nm.matter_store.store import MatterStore
    from nm.shared import identifiers

    class CutOffAfter:
        def __init__(self, db, left):
            self._db, self._left = db, left

        def execute(self, *given):
            if not self._left:
                raise CutOff
            self._left -= 1
            return self._db.execute(*given)

    store, account = matter_store.open_store(folder, key), identifiers.new("user")
    matter = "new" if first else store.send(expected_revision=0, account=account, matter="new", words="One.", request=identifiers.new("request"))["matter"]
    real, left = MatterStore._send, 0

    def count():
        with closing(sqlite3.connect(folder / "matters.db")) as db:
            return [db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in ("matter", "entry", "turn", "inbox", "request")] + \
                [db.execute("SELECT coalesce(sum(changes), 0) FROM matter").fetchone()[0]]
    before = count()
    while True:
        monkeypatch.setattr(MatterStore, "_send", lambda self, db, _left=left, **given: real(self, CutOffAfter(db, _left), **given))
        again = MatterStore(store._database, key)
        try:
            again.send(expected_revision=0 if first else 1, account=account, matter=matter, words="Two.", request=identifiers.new("request"))
            break
        except CutOff:
            assert count() == before, f"cut off after {left} statements"
            left += 1
    assert left >= 7
    after = count()
    assert after[1] == before[1] + 1 and after[3] == before[3] + 1
    store.close()
