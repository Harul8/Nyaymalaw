"""One program that writes, for the tests that run two at once or kill one (docs/03_design/data.md, section 11).

    python -m tests.writer NAME FOLDER HOW-MANY

It writes messages and events, and says each one's number only once NM has said that it is saved.
"""
import sys
from pathlib import Path

from nm import installation, matter_store, records
from nm.shared import identifiers, locking


def main(name: str, folder: Path, how_many: int) -> None:
    records.open_book(name, folder)
    store = matter_store.open_store(folder, locking.find(folder / installation.KEY))
    account, matter = identifiers.new("user"), "new"
    for number in range(how_many):
        sent = store.send(expected_revision=number, account=account, matter=matter, words=f"Message {number} from {name}.", request=identifiers.new("request"))
        matter = sent["matter"]
        event = identifiers.new("event")
        records.event(event=event, edge="end", belongs_to=records.run(), step="run", part=name, outcome="done")
        print(account, matter, sent["entry"], event, flush=True)
    store.close()
    records.close()


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]))
