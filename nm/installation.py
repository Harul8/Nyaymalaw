"""Makes NM's store on a new computer: the store key, the three database files and the files folder (docs/03_design/data.md, sections 2
to 4). It makes a store only where there is none. It grows into the whole installation in S17.

    python -m nm.installation [--data FOLDER]                   makes the store
    python -m nm.installation --key openai [--data FOLDER]      asks for NM's key to a service, and keeps it protected by Windows
    python -m nm.installation --key openai --from .env          the same, with the key taken from a file of settings the owner already has
    python -m nm.installation --key google --from FILE          NM's registration with Google, from the file that Google gives (DR-028)
    python -m nm.installation --key gmail [--data FOLDER]       asks for the sender and its Gmail app password
    python -m nm.installation --upgrade-accounts --data FOLDER  updates the accounts schema in place
    python -m nm.installation --import-owner DIR --data FOLDER  imports the sole eligible administrator's email and one-way password
    python -m nm.installation --let-in ADDRESS [--data FOLDER]  lets in whoever Google says has this email address, until joining is built
    python -m nm.installation --allow-norton [--data FOLDER]    allows the connections that Norton opens, until the public launch (DR-026)
"""
from __future__ import annotations

import json
import re
import sys
from getpass import getpass
from pathlib import Path

from nm import gateway
from nm.front_door import accounts
from nm.front_door.email_access import address_of
from nm.front_door.passwords import legacy
from nm.matter_store import shape as matters
from nm.records import shape as records
from nm.shared import database, locking, rehearsal
from nm.shared.failures import Failure
from nm.shared.place import WrongPlace, check_place, folder_given

KEY = "store.key"
FILES = "files"
REHEARSAL_SHAPES = {matters.NAME: matters.SHAPE, accounts.NAME: accounts.SHAPE, records.NAME: records.SHAPE}
REHEARSAL_FILES = (*REHEARSAL_SHAPES, KEY, FILES)
REHEARSAL_PROTECTED = frozenset(REHEARSAL_SHAPES)


def make_store(folder: Path, *, rehearsal_key_check: bool = False) -> locking.Key:
    if folder.exists() and any(folder.iterdir()):
        raise WrongPlace("the data folder must be new or empty: nothing that is there is ever written over")
    folder.mkdir(parents=True, exist_ok=True)
    key = locking.Key.new()
    locking.keep(key, folder / KEY)
    database.create(folder / matters.NAME, matters.SHAPE, key)
    database.create(folder / accounts.NAME, accounts.SHAPE, key)
    database.create(folder / records.NAME, records.SHAPE, key if rehearsal_key_check else None)
    (folder / FILES).mkdir()
    return key


def make_rehearsal(folder: Path, mode: str, port: int, *, joining: bool = False) -> Path:
    """Prepare a newly invented store and bind its identity to an explicit mode."""
    if mode not in rehearsal.MODES or type(port) is not int or not 0 < port < 65536 or folder.is_symlink() or folder.is_junction() or type(joining) is not bool:
        raise Failure("handover.refused")
    make_store(folder, rehearsal_key_check=True)
    return rehearsal.seal_new(folder, mode, port, REHEARSAL_SHAPES, REHEARSAL_FILES, KEY, joining=joining)


def take_key(folder: Path, service: str, file: Path | None) -> str:
    if service not in gateway.keys.SERVICES:
        raise WrongPlace(f"NM uses no service called {service!r}. It uses: {', '.join(gateway.keys.SERVICES)}")
    # No way shows the key.
    if service == "google":
        if file is None:
            raise WrongPlace("Google's is taken from the file that Google gives: add --from and the file")
        given = _registration_in(file)
    elif service == "gmail":
        given = _gmail_registration(file)
    else:
        given = _key_in(file, gateway.keys.USUALLY_CALLED[service]) if file else getpass(f"NM's key to {service} (it will not be shown): ").strip()
    if not given:
        raise WrongPlace("no key was given")
    gateway.keys.keep(folder, service, given)
    return f"The key to {service} is kept, protected by Windows, in {folder}"


def _gmail_registration(file: Path | None) -> str:
    try:
        if file:
            settings = json.loads(_words_of(file))
        else:
            settings = {"sender": input("Gmail sender address: "), "password": getpass("Gmail app password (hidden): ")}
        sender, password = address_of(settings["sender"]), "".join(settings["password"].split())
        if not re.fullmatch(r"[A-Za-z0-9]{16}", password):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError, Failure):
        raise WrongPlace("Gmail needs a sender and a 16-character app password") from None
    return json.dumps({"sender": sender, "password": password})


def import_owner(folder: Path, source: Path) -> str:
    """Read legacy JSON as data. Never take a role, a session, any other account, or any other file."""
    key = locking.find(folder / KEY)
    accounts.upgrade(folder, key)
    store = accounts.Accounts.in_folder(folder, key)
    try:
        access = store.email_access()
        if access.owner_imported():
            return "The imported account was preserved"
        email, credential, name = _legacy_owner(source)
        try:
            added = access.import_legacy(email, credential, name)
        except Failure as refused:
            if refused.kind != "ImportConflict":
                raise
            raise WrongPlace("the legacy owner's address belongs to an existing account; the import cannot replace it") from None
    finally:
        store.close()
    return "One email account was imported" if added else "That address is already in the destination. Its account was preserved"


def _legacy_owner(source: Path) -> tuple[str, str, str]:
    matches = []
    unreadable = 0
    for file in source.glob("*.nm"):
        raw = file.read_bytes()
        if not raw.lstrip().startswith(b"{"):
            unreadable += 1
            continue
        try:
            row = json.loads(raw)
        except (UnicodeError, ValueError):
            raise WrongPlace("a legacy account record could not be read") from None
        if isinstance(row, dict) and row.get("user_type") == "admin":
            matches.append(row)
    if len(matches) != 1:
        raise WrongPlace(f"the legacy directory must contain one readable administrator record ({unreadable} unreadable records)")
    try:
        row = matches[0]
        identity = row["identity"]
        email = address_of(identity["email"])
        if row.get("suspended") or identity["id"].strip().casefold() != email:
            raise ValueError
        return email, legacy(row["credential"]), str(identity.get("name") or "")
    except (ValueError, KeyError, TypeError, AttributeError, Failure):
        raise WrongPlace("the legacy administrator does not have an eligible email and password") from None


def _registration_in(file: Path) -> str:
    try:
        web = json.loads(_words_of(file))["web"]
        return json.dumps({"client": str(web["client_id"]), "secret": str(web["client_secret"])})
    except (ValueError, KeyError, TypeError):
        raise WrongPlace(f"{file} is not the file Google gives for a web application") from None


def _words_of(file: Path) -> str:
    try:
        return file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        # Not passed on with its cause: the error can carry what the file holds.
        raise WrongPlace(f"{file} cannot be read as a file of settings") from None


def let_in(folder: Path, email: str) -> str:
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise WrongPlace("that is not an email address")
    known = accounts.Accounts.in_folder(folder, locking.find(folder / KEY))
    known.let_in(email)
    known.close()
    return "Whoever Google says has that address can now sign in"


def _key_in(file: Path, called: str) -> str:
    for line in _words_of(file).splitlines():
        name, _, value = line.partition("=")
        if name.strip() == called:
            return value.strip().strip("\"'")
    raise WrongPlace(f"{file} has no line that begins {called}=")


def work(words: list[str]) -> str:
    folder = folder_given(words)
    if {"--key", "--allow-norton", "--let-in", "--upgrade-accounts", "--import-owner"} & set(words):
        if not (folder / KEY).exists():
            raise WrongPlace(f"there is no store of NM's in {folder}")
    if "--key" in words:
        return take_key(folder, words[words.index("--key") + 1], Path(words[words.index("--from") + 1]) if "--from" in words else None)
    if "--let-in" in words:
        return let_in(folder, words[words.index("--let-in") + 1])
    if "--import-owner" in words:
        return import_owner(folder, Path(words[words.index("--import-owner") + 1]))
    if "--upgrade-accounts" in words:
        changed = accounts.upgrade(folder, locking.find(folder / KEY))
        return "The accounts file was updated" if changed else "The accounts file is already current"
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
