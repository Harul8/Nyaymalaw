"""Local rehearsal identity, checked before any process opens a store."""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

from nm import CODE_VERSION
from nm.shared import locking
from nm.shared.database import Shape, matches_shape
from nm.shared.failures import Failure

MANIFEST = "rehearsal.json"
LAUNCHED_BUILD = "NM_REHEARSAL_BUILD"
LAUNCHED_PID = "NM_REHEARSAL_PID"
ROOT = Path(__file__).resolve().parents[2]
MODES = {
    "scripted": ("standins.start", ("standins.worker", "standins.web_server")),
    "password-only": ("standins.start", ("standins.worker", "nm.web_server")),
}
_SUFFIXES = frozenset({".py", ".json", ".html", ".js", ".css", ".svg", ".woff2", ".txt", ".md", ".toml"})
_LIMIT = 16384


@dataclass(frozen=True)
class Rehearsal:
    folder: Path
    mode: str
    build: str
    joining_open: bool


def build_id(root: Path = ROOT) -> str:
    """Fingerprint the code and assets the processes actually load, not the git label."""
    paths = [root / "requirements.txt", root / "pyproject.toml"]
    for package in ("nm", "standins"):
        paths.extend(path for path in (root / package).rglob("*")
                     if path.is_file() and path.suffix in _SUFFIXES and "__pycache__" not in path.parts)
    digest = hashlib.sha256()
    for path in sorted(paths):
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            raise Failure("store.version_mismatch", kind="Source")
        digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


_settled: dict[Path, str] = {}


def release(root: Path = ROOT) -> str:
    """The release actually running, as every record of a step carries it (3I, Install and identify): the code version and the exact
    build fingerprint, so a step taken after an upgrade or a reversal names the build that took it. A program settles it at start."""
    if root not in _settled:
        _settled[root] = f"{CODE_VERSION}+{build_id(root)[:16]}"
    return _settled[root]


def settle(build: str, root: Path = ROOT) -> str:
    """At start, the release is the build the start verified, never a later reading of files that may have changed since."""
    return _settled.setdefault(root, f"{CODE_VERSION}+{build[:16]}")


def compatible(shapes: dict[str, Shape], root: Path = ROOT) -> dict:
    """A different exact build is eligible only with the same code, data and card contracts."""
    cards = {}
    package = root / "nm"
    contracts = set(package.rglob("cards.py")) | set(package.rglob("*_cards.py"))
    if (console := package / "owner_console.py").is_file():
        contracts.add(console)
    for path in sorted(contracts):
        cards[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"code": CODE_VERSION, "cards": cards,
            "stores": {name: [shape.holds, shape.version, shape.fingerprint] for name, shape in sorted(shapes.items())}}


def _identity(path: Path) -> list[int]:
    if path.is_symlink() or path.is_junction():
        raise Failure("handover.refused")
    found = path.stat()
    return [found.st_dev, found.st_ino]


def _files(folder: Path, names: tuple[str, ...]) -> dict[str, list[int]]:
    return {name: _identity(folder / name) for name in names}


def seal_new(folder: Path, mode: str, port: int, shapes: dict[str, Shape], names: tuple[str, ...], key_name: str, *, joining: bool = False) -> Path:
    """Called only after creating an empty disposable store. No existing manifest is overwritten."""
    if mode not in MODES or type(port) is not int or not 0 < port < 65536 or type(joining) is not bool:
        raise Failure("handover.refused")
    folder = folder.resolve(strict=True)
    content = {"format": 1, "root": str(folder), "identity": _identity(folder),
               "files": _files(folder, names), "key_digest": hashlib.sha256((folder / key_name).read_bytes()).hexdigest(),
               "mode": mode, "port": port, "joining": joining,
               "builds": [build_id()], "compatible": compatible(shapes)}
    manifest = folder / MANIFEST
    with manifest.open("x", encoding="utf-8") as new:
        json.dump(content, new, sort_keys=True, indent=2)
    return manifest


def _arguments(words: list[str]) -> tuple[dict[str, str], set[str]]:
    values, flags = {}, set()
    options = iter(words[1:])
    for word in options:
        if word in ("--data", "--port", "--rehearsal") and word not in values:
            value = next(options, "")
            if not value or value.startswith("--"):
                raise Failure("handover.refused")
            values[word] = value
        elif word in ("--real-sign-in", "--stop-when-input-closes") and word not in flags:
            flags.add(word)
        else:
            raise Failure("handover.refused")
    if values.keys() != {"--data", "--port", "--rehearsal"}:
        raise Failure("handover.refused")
    return values, flags


def verify(words: list[str], module: str | None, programs: tuple[str, ...] | None,
           shapes: dict[str, Shape], names: tuple[str, ...], key_name: str, protected: frozenset[str]) -> Rehearsal:
    """Validate the same explicit manifest independently in each actual starting process."""
    try:
        values, flags = _arguments(words)
        folder, expected = _load(Path(values["--rehearsal"]), Path(values["--data"]))
        mode = expected["mode"]
        if type(expected["joining"]) is not bool:
            raise Failure("handover.refused")
        launcher, pair = MODES[mode]
        if (type(expected["port"]) is not int or not 0 < expected["port"] < 65536 or int(values["--port"]) != expected["port"]
                or ("--real-sign-in" in flags) != (mode == "password-only")
                or (module == launcher and programs != pair)
                or (module != launcher and (module not in pair or programs is not None))):
            raise Failure("handover.refused")
        current = build_id()
        builds = expected["builds"]
        launch_pid = os.environ.get(LAUNCHED_PID, "")
        if expected["compatible"] != compatible(shapes):
            raise Failure("store.version_mismatch", kind="Contracts")
        if (not isinstance(builds, list) or not builds or len(builds) > 4
                or any(not isinstance(build, str) or len(build) != 64 for build in builds)
                or current not in builds):
            raise Failure("store.version_mismatch", kind="NotAdmitted")
        if module in pair and (os.environ.get(LAUNCHED_BUILD) != current
                               or not launch_pid.isascii() or not launch_pid.isdecimal() or int(launch_pid) <= 0):
            raise Failure("store.version_mismatch", kind="NotLaunched")
        _key_present(folder, key_name)
        if expected["files"] != _files(folder, names):
            raise Failure("handover.refused")
        # Refuse pre-existing links within the rehearsal's storage, including sidecars and fallback files.
        for child in folder.rglob("*"):
            if child.is_symlink() or child.is_junction() or not child.resolve().is_relative_to(folder):
                raise Failure("handover.refused", kind="Links")
            if child.is_file() and child.stat().st_nlink != 1:
                raise Failure("handover.refused", kind="Links")
        if module == launcher:
            # Immutable read-only schema inspection cannot see a pending WAL. This
            # clean-stop rehearsal holds such recovery for S2 and S40 before writing.
            for name in shapes:
                wal = folder / (name + "-wal")
                if wal.is_file() and wal.stat().st_size:
                    raise Failure("store.version_mismatch", kind="NotStopped")
        _stores_fit(folder, expected, shapes, key_name, protected)
        return Rehearsal(folder, mode, current, expected["joining"])
    except (OSError, KeyError, ValueError, TypeError, UnicodeError):
        raise Failure("handover.refused") from None


def _load(manifest: Path, supplied: Path) -> tuple[Path, dict]:
    """The manifest, checked to belong to exactly this data folder before anything else in it is trusted."""
    if manifest.name != MANIFEST or manifest.is_symlink() or manifest.stat().st_size > _LIMIT:
        raise Failure("handover.refused")
    with manifest.open(encoding="utf-8") as source:
        expected = json.load(source)
    if not isinstance(expected, dict) or expected.keys() != {"format", "root", "identity", "files", "key_digest",
                                                              "mode", "port", "joining", "builds", "compatible"}:
        raise Failure("handover.refused")
    if supplied.is_symlink() or supplied.is_junction():
        raise Failure("handover.refused")
    folder = supplied.resolve(strict=True)
    if (type(expected["format"]) is not int or expected["format"] != 1 or expected["root"] != str(folder)
            or manifest.resolve().parent != folder or expected["identity"] != _identity(folder) or expected["mode"] not in MODES):
        raise Failure("handover.refused")
    return folder, expected


def _key_present(folder: Path, key_name: str) -> None:
    """A removed store key is named as such, so the refusal can say how to recover; it is never mistaken for a wrong folder."""
    key_file = folder / key_name
    if not key_file.is_file() or key_file.is_symlink():
        raise Failure("store.key_missing")


def _stores_fit(folder: Path, expected: dict, shapes: dict[str, Shape], key_name: str, protected: frozenset[str]) -> None:
    key_file = folder / key_name
    if hashlib.sha256(key_file.read_bytes()).hexdigest() != expected["key_digest"]:
        raise Failure("store.key_missing")
    key = locking.find(key_file)
    for name, shape in shapes.items():
        if not matches_shape(folder / name, shape, key if name in protected else None):
            raise Failure("store.version_mismatch", kind="Shape")


def admit(folder: Path, shapes: dict[str, Shape], names: tuple[str, ...], key_name: str, protected: frozenset[str]) -> dict[str, list[str] | str]:
    """Admit the build of this code to a stopped rehearsal installation (S17 clean upgrade). Only a build with the same code, card and
    store contracts is admitted, after the store key and all three store shapes are checked. The admitted build replaces the list: no
    earlier build stays able to start, so there is no silent downgrade. Going back is the same explicit command run from the earlier
    build. The manifest is replaced whole or not at all."""
    try:
        folder, expected = _load(folder / MANIFEST, folder)
        builds = expected["builds"]
        if not isinstance(builds, list) or any(not isinstance(build, str) or len(build) != 64 for build in builds):
            raise Failure("handover.refused")
        if expected["compatible"] != compatible(shapes):
            raise Failure("store.version_mismatch", kind="Contracts")
        _key_present(folder, key_name)
        if expected["files"] != _files(folder, names):
            raise Failure("handover.refused")
        for name in shapes:
            # A store still being written belongs to a running pair: admission waits until NM has stopped.
            wal = folder / (name + "-wal")
            if wal.is_file() and wal.stat().st_size:
                raise Failure("handover.refused", kind="NotStopped")
        _stores_fit(folder, expected, shapes, key_name, protected)
        current = build_id()
        admitted = expected | {"builds": [current]}
        manifest, staged = folder / MANIFEST, folder / (MANIFEST + ".new")
        staged.unlink(missing_ok=True)
        with staged.open("x", encoding="utf-8") as new:
            json.dump(admitted, new, sort_keys=True, indent=2)
            new.flush()
            os.fsync(new.fileno())
        os.replace(staged, manifest)
        return {"previous": builds, "admitted": current}
    except (OSError, KeyError, ValueError, TypeError, UnicodeError):
        raise Failure("handover.refused") from None
