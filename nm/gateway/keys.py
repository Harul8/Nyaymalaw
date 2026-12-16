"""The keys to the services outside NM (docs/03_design/part-11-gateway.md, section 2). Only the gateway reads them.

Each is in a file of its own in NM's data folder, protected by Windows for the account NM runs under. The owner enters it, once, through the
installation (nm/installation.py). It is never in a record, a log, or a file of NM's code.
"""
from __future__ import annotations

import os
from pathlib import Path

from nm.shared import locking
from nm.shared.failures import Failure

SERVICES = ("openai", "google", "gmail")
#: What a key is called in a file of settings, where the owner already has it in one. Google gives a file of its own.
USUALLY_CALLED = {"openai": "OPENAI_API_KEY"}


def _file(folder: Path, service: str) -> Path:
    return folder / f"{service}.key"


def keep(folder: Path, service: str, key: str) -> None:
    """Keeps the key, in the place of an earlier one if there was one."""
    new = _file(folder, service).with_suffix(".new")
    new.unlink(missing_ok=True)
    locking.keep_secret(key.encode("ascii"), new)
    os.replace(new, _file(folder, service))


def held(folder: Path, service: str) -> bool:
    return _file(folder, service).exists()


def find(folder: Path, service: str) -> str:
    try:
        return locking.find_secret(_file(folder, service)).decode("ascii")
    except locking.SecretMissing as error:
        raise Failure("gateway.key_missing") from error
