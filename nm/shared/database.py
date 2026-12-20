"""NM's database files (docs/03_design/data.md, sections 2, 3 and 9), and the library's, which are only read. This is the only code that
opens one.

- A change is saved whole or not at all, and counts as saved only once the disk holds it.
- Writers take turns. One that has waited past its bound is told `store.busy`.
- A file that is missing is never made again by itself. Only the installation and a restore make one, complete beside its place, and
  then put there in one step. Taken from the archive (DR-019): `Archived/nm/shared/sqlite_creation.py`.
- A file whose version this code does not know is not opened.
"""
from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Connection as Connection

from nm.shared import clock
from nm.shared.failures import Failure
from nm.shared.locking import Key

#: How long a writer waits for its turn (data.md, section 12).
WAIT_SECONDS = 5.0
_LOOK_AGAIN_SECONDS = 0.01
_KEY_CHECK = "the key fits"

_BUSY = frozenset({sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED})
_DAMAGED = frozenset({sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB})
_NOT_WRITTEN = frozenset({sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_READONLY, sqlite3.SQLITE_CANTOPEN})


class StoreMistake(Exception):
    """NM's code asked the database for something it refuses, such as a change to a saved entry. It has no code of its own, so it is
    recorded as unclassified."""


@dataclass(frozen=True)
class Shape:
    """What a file holds: its tables, as the SQL that makes them."""
    holds: str
    version: int
    tables: str

    @property
    def fingerprint(self) -> str:
        """Of the tables themselves, so that a changed shape can never pass as the old one, even if its version was not raised."""
        return hashlib.sha256(self.tables.encode("utf-8")).hexdigest()


def matches_shape(path: Path, shape: Shape, key: Key | None = None) -> bool:
    """Compare the actual stored schema with the known creation SQL before a rehearsal writes."""
    try:
        db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
        try:
            actual = db.execute("SELECT holds, version, shape, key_check FROM about").fetchall()
            if len(actual) != 1 or actual[0][:3] != (shape.holds, shape.version, shape.fingerprint):
                return False
            expected = sqlite3.connect(":memory:")
            try:
                _make(expected, shape, None)
                objects = "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name"
                if db.execute(objects).fetchall() != expected.execute(objects).fetchall():
                    return False
            finally:
                expected.close()
            check = actual[0][3]
            return (check is None) if key is None else bool(check and key.unlock(check, f"{shape.holds}/about/key_check") == _KEY_CHECK)
        finally:
            db.close()
    except sqlite3.Error:
        raise Failure("store.version_mismatch") from None


def engine() -> str:
    """The version of the database engine actually loaded, for the installation's qualification record."""
    return sqlite3.sqlite_version


def copy_whole(source: Path, destination: Path) -> None:
    """A whole copy of a stopped store into a new file, through the engine's own backup, for measuring the space a backup and restore
    need (S17). The source is read as unchanging, so nothing is added beside it; the destination must not exist."""
    with open(destination, "xb"):
        pass
    reading = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    writing = sqlite3.connect(destination)
    try:
        reading.backup(writing)
    finally:
        writing.close()
        reading.close()


def create(path: Path, shape: Shape, key: Key | None = None) -> None:
    """For the installation and a restore only. Refuses if a file is already there."""
    beside = path.with_name(path.name + ".being-made")
    beside.unlink(missing_ok=True)
    db = sqlite3.connect(beside, isolation_level=None)
    try:
        db.execute("PRAGMA synchronous=FULL")
        _make(db, shape, key)
        # Kept in the file from now on: readers do not wait for the writer.
        db.execute("PRAGMA journal_mode=WAL")
    finally:
        db.close()
    try:
        # Windows rename refuses to replace an existing filename. POSIX rename would overwrite it.
        if os.name == "nt":
            beside.rename(path)
        else:
            os.link(beside, path)
    finally:
        beside.unlink(missing_ok=True)


def _make(db: sqlite3.Connection, shape: Shape, key: Key | None) -> None:
    db.executescript("BEGIN IMMEDIATE;\nCREATE TABLE about (holds TEXT NOT NULL, version INTEGER NOT NULL, shape TEXT NOT NULL, "
                     f"key_check BLOB) STRICT;\n{shape.tables}\nCOMMIT;")
    db.execute("INSERT INTO about VALUES (?, ?, ?, ?)", (shape.holds, shape.version, shape.fingerprint,
                                                         key and key.lock(_KEY_CHECK, f"{shape.holds}/about/key_check")))


class Database:
    """One of NM's database files. It can be used from several threads at once."""

    def __init__(self, path: Path, shape: Shape, *, key: Key | None = None, wait_seconds: float = WAIT_SECONDS):
        self._path, self._shape, self._key, self._wait = path, shape, key, wait_seconds
        self._lock, self._idle, self._closed = threading.Lock(), [], False
        self._give_back(self._open())  # a file that cannot be used is found at once

    @classmethod
    def upgrade(cls, path: Path, before: Shape, after: Shape, statements: tuple[str, ...], *, key: Key) -> bool:
        try:
            previous = cls(path, before, key=key)
        except Failure as refused:
            if refused.code != "store.version_unknown":
                raise
            current = cls(path, after, key=key)
            current.close()
            return False
        try:
            with previous.writing() as db:
                about = db.execute("SELECT holds, version, shape FROM about").fetchone()
                if tuple(about) == (after.holds, after.version, after.fingerprint):
                    return False
                if tuple(about) != (before.holds, before.version, before.fingerprint):
                    raise Failure("store.version_unknown")
                for statement in statements:
                    db.execute(statement)
                db.execute("UPDATE about SET version = ?, shape = ?", (after.version, after.fingerprint))
            return True
        finally:
            previous.close()

    def write[T](self, work: Callable[[sqlite3.Connection], T]) -> T:
        """SQLite takes the writer lock before the first read. No automatic retries."""
        with self.writing() as db:
            return work(db)

    @contextmanager
    def reading(self) -> Iterator[sqlite3.Connection]:
        """Everything read inside the block is as it was at one moment."""
        with self._transaction("BEGIN") as db:
            yield db

    @contextmanager
    def writing(self) -> Iterator[sqlite3.Connection]:
        """Everything changed inside the block is saved together at its end, or, if the block fails, not at all. No model call and
        no network call is ever made inside one."""
        with self._transaction("BEGIN IMMEDIATE") as db:
            yield db

    def close(self) -> None:
        with self._lock:
            self._closed = True
            while self._idle:
                self._idle.pop().close()

    @contextmanager
    def _transaction(self, begin: str) -> Iterator[sqlite3.Connection]:
        db = self._take()
        try:
            db.execute(begin)
            yield db
            db.execute("COMMIT")
        except sqlite3.Error as error:
            db.close()  # whatever was not saved goes with it
            raise self._as_nm_says_it(error) from error
        except BaseException:
            db.close()
            raise
        self._give_back(db)

    def _open(self) -> sqlite3.Connection:
        until = clock.running_seconds() + self._wait
        while True:
            if not self._path.exists():
                raise Failure("store.file_missing")
            db = None
            try:
                db = sqlite3.connect(f"{self._path.resolve().as_uri()}?mode=rw", uri=True, isolation_level=None, timeout=self._wait,
                                     check_same_thread=False)
                self._settle(db)
                return db
            except sqlite3.Error as error:
                if db is not None:
                    db.close()
                # When one of NM's programs has just crashed, Windows takes a moment to let go of what it held, up to 0.03 seconds
                # as measured on 16 December 2026. Opening waits its turn for that, as a writer does.
                if getattr(error, "sqlite_errorcode", None) != sqlite3.SQLITE_IOERR_TRUNCATE or clock.running_seconds() > until:
                    raise self._as_nm_says_it(error) from error
            except Failure:
                db.close()
                raise
            time.sleep(_LOOK_AGAIN_SECONDS)

    def _settle(self, db: sqlite3.Connection) -> None:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA synchronous=FULL")      # saved means on the disk
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA temp_store=MEMORY")     # nothing is set aside in a file of SQLite's own
        db.execute("PRAGMA secure_delete=ON")      # what is deleted is written over
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'about'").fetchone():
            raise Failure("store.version_unknown")
        about = db.execute("SELECT * FROM about").fetchone()
        if about is None or (about["holds"], about["version"], about["shape"]) != (self._shape.holds, self._shape.version,
                                                                                   self._shape.fingerprint):
            raise Failure("store.version_unknown")
        if self._key is not None:
            if about["key_check"] is None:
                raise Failure("store.key_missing")
            self._key.unlock(about["key_check"], f"{self._shape.holds}/about/key_check")

    def _as_nm_says_it(self, error: sqlite3.Error) -> Exception:
        """SQLite's error, as NM's code for it. A mistake in NM's own code has none, and is recorded as unclassified."""
        # SQLite's main codes. The rest of the number says more about the same fault.
        number = (getattr(error, "sqlite_errorcode", None) or 0) & 0xFF
        if number in _BUSY:
            # The writer lock was not had in time, or the commit could not finish: the connection is closed and nothing is saved.
            return Failure("store.busy", kind="Contention")
        if number in _DAMAGED:
            return Failure("store.file_damaged")
        if number in _NOT_WRITTEN:
            return Failure("store.write_failed" if self._path.exists() else "store.file_missing")
        return StoreMistake(f"SQLite refused what NM's code asked of it ({getattr(error, 'sqlite_errorname', None)})")

    def _take(self) -> sqlite3.Connection:
        with self._lock:
            if self._idle:
                return self._idle.pop()
        return self._open()

    def _give_back(self, db: sqlite3.Connection) -> None:
        with self._lock:
            if not self._closed:
                self._idle.append(db)
                return
        db.close()


class HeldFile:
    """A database that NM only ever reads, such as a store of the law library. SQLite is told that the file never changes, so it writes
    nothing beside it, not even a lock (DR-019)."""

    def __init__(self, path: Path, *, code: str):
        self._at, self._code = f"{path.resolve().as_uri()}?mode=ro&immutable=1", code

    @contextmanager
    def reading(self) -> Iterator[sqlite3.Connection]:
        db = None
        try:
            db = sqlite3.connect(self._at, uri=True)
            db.row_factory = sqlite3.Row
            yield db
        except sqlite3.Error as error:
            raise Failure(self._code, kind="CannotBeRead") from error
        finally:
            if db is not None:
                db.close()


class InMemory(Database):
    """The same, held in memory and gone when it is closed: for the stand-ins that other parts are tested with."""

    def __init__(self, shape: Shape, *, key: Key | None = None):
        self._shape, self._key = shape, key
        self._turn = threading.RLock()
        self._only = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        _make(self._only, shape, key)
        self._settle(self._only)

    @contextmanager
    def _transaction(self, begin: str) -> Iterator[sqlite3.Connection]:
        with self._turn:
            self._only.execute(begin)
            try:
                yield self._only
                self._only.execute("COMMIT")
            except BaseException:
                self._only.execute("ROLLBACK")
                raise

    def close(self) -> None:
        self._only.close()
