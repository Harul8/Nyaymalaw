"""Makes NM's store on a new computer: the store key, the three database files and the files folder (docs/03_design/data.md, sections 2
to 4). It makes a store only where there is none. It grows into the whole installation in S17.

    python -m nm.installation [--data FOLDER]                   makes the store
    python -m nm.installation --key openai [--data FOLDER]      asks for NM's key to a service, and keeps it protected by Windows
    python -m nm.installation --key openai --from .env          the same, with the key taken from a file of settings the owner already has
    python -m nm.installation --allow-norton [--data FOLDER]    allows the connections that Norton opens, until the public launch (DR-026)
"""
from __future__ import annotations

import sys
from getpass import getpass
from pathlib import Path

from nm import gateway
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


def take_key(folder: Path, service: str, file: Path | None) -> str:
    if service not in gateway.keys.SERVICES:
        raise WrongPlace(f"NM uses no service called {service!r}. It uses: {', '.join(gateway.keys.SERVICES)}")
    # Neither way shows the key.
    given = _key_in(file, gateway.keys.USUALLY_CALLED[service]) if file else getpass(f"NM's key to {service} (it will not be shown): ").strip()
    if not given:
        raise WrongPlace("no key was given")
    gateway.keys.keep(folder, service, given)
    return f"The key to {service} is kept, protected by Windows, in {folder}"


def _key_in(file: Path, called: str) -> str:
    try:
        lines = file.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError):
        # Not passed on with its cause: the error can carry what the file holds.
        raise WrongPlace(f"{file} cannot be read as a file of settings") from None
    for line in lines:
        name, _, value = line.partition("=")
        if name.strip() == called:
            return value.strip().strip("\"'")
    raise WrongPlace(f"{file} has no line that begins {called}=")


def work(words: list[str]) -> str:
    folder = folder_given(words)
    if "--key" in words or "--allow-norton" in words:
        if not (folder / KEY).exists():
            raise WrongPlace(f"there is no store of NM's in {folder}")
    if "--key" in words:
        return take_key(folder, words[words.index("--key") + 1], Path(words[words.index("--from") + 1]) if "--from" in words else None)
    if "--allow-norton" in words:
        gateway.allow_norton(folder)
        return "NM now allows the connections that Norton opens on this computer, and no other's (DR-026)"
    check_place(folder)
    make_store(folder)
    return f"NM's store is made, in {folder}"


if __name__ == "__main__":
    try:
        print(work(sys.argv))
    except WrongPlace as problem:
        raise SystemExit(f"Nothing was done: {problem}.") from problem
