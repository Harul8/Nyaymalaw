"""Makes NM's store on a new computer: the store key, the three database files and the files folder (docs/03_design/data.md, sections 2
to 4). It makes a store only where there is none. It grows into the whole installation in S17.

    python -m nm.installation [--data FOLDER]
"""
from __future__ import annotations

import sys
from pathlib import Path

from nm.front_door import accounts
from nm.matter_store import shape as matters
from nm.records import shape as records
from nm.shared import database, locking
from nm.shared.place import WrongPlace, check_place, folder_given

KEY = "store.key"
FILES = "files"


def make_store(folder: Path) -> locking.Key:
    if folder.exists() and any(folder.iterdir()):
        raise WrongPlace("the data folder must be new or empty: nothing that is there is ever written over")
    folder.mkdir(parents=True, exist_ok=True)
    key = locking.Key.new()
    locking.keep(key, folder / KEY)
    database.create(folder / matters.NAME, matters.SHAPE, key)
    database.create(folder / accounts.NAME, accounts.SHAPE, key)
    database.create(folder / records.NAME, records.SHAPE)
    (folder / FILES).mkdir()
    return key


if __name__ == "__main__":
    where = folder_given(sys.argv)
    try:
        check_place(where)
        make_store(where)
    except WrongPlace as problem:
        raise SystemExit(f"Nothing was made: {problem}.") from problem
    print(f"NM's store is made, in {where}")
