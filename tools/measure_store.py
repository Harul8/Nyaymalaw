"""Measures the store on this computer's own disk, with invented words (docs/03_design/data.md, section 11). It costs nothing.

    python -m tools.measure_store FOLDER [HOW-MANY]

FOLDER is made for this and removed at the end.
"""
from __future__ import annotations

import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

from nm import installation, matter_store, records
from nm.shared import identifiers


def timed(what, how_many: int) -> str:
    took = []
    for number in range(how_many):
        began = time.perf_counter()
        what(number)
        took.append((time.perf_counter() - began) * 1000)
    took.sort()
    return f"middle {statistics.median(took):.2f} ms, 99 in 100 under {took[int(how_many * 0.99)]:.2f} ms, slowest {took[-1]:.2f} ms"


def size(folder: Path, name: str) -> int:
    return sum(path.stat().st_size for path in folder.glob(f"{name}*"))


def main(folder: Path, how_many: int) -> None:
    key = installation.make_store(folder)
    records.open_book("worker", folder)
    store = matter_store.open_store(folder, key)
    account, words = identifiers.new("user"), "The tenant was served on the fourth of May, and has not replied. " * 8
    matter = store.send(account=account, matter="new", words=words, request=identifiers.new("request"))["matter"]
    event = {"edge": "end", "belongs_to": records.run(), "step": "run", "part": "worker", "outcome": "done"}

    def directly(_):
        with store._database.writing() as db:
            store._send(db, account=account, matter=matter, words=words)
    print("one event:                        ", timed(lambda _: records.event(event=identifiers.new("event"), **event), 500))
    print("one message, its save alone:      ", timed(directly, 500))
    print("one message, with its two events: ", timed(lambda _: store.send(account=account, matter=matter, words=words,
                                                                        request=identifiers.new("request")), 500))
    print("reading a conversation of 1,001:  ", timed(lambda _: store.conversation(account=account, matter=matter), 20))
    store.close()
    records.close()

    before, began = size(folder, "records.db"), time.perf_counter()
    both = [subprocess.Popen([sys.executable, "-m", "tests.writer", name, str(folder), str(how_many)], stdout=subprocess.DEVNULL)
            for name in ("worker", "web server")]
    ended = [one.wait() for one in both]
    took = time.perf_counter() - began
    print(f"two programs at once, {how_many:,} messages and {how_many:,} events each: {took:.0f} s, ended {ended}")
    print(f"each message: {took / how_many * 1000:.2f} ms, two at once; records grew {(size(folder, 'records.db') - before) / how_many / 2:.0f} "
          "bytes a message, in three events")
    print(f"lines set apart because the records were busy: {sum(1 for _ in folder.glob('records-emergency*'))}")


if __name__ == "__main__":
    where = Path(sys.argv[1])
    try:
        main(where, int(sys.argv[2]) if len(sys.argv) > 2 else 1_000)
    finally:
        shutil.rmtree(where)
