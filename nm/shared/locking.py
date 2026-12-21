"""Locking (docs/03_design/data.md, section 4): how matter content and personal details are kept unreadable on the disk.

Each locked field is tied to the record it belongs to, so it cannot be read as part of another, and carries its own check, so one that
was damaged or changed is found and never misread. What is locked with is AES-256-GCM, from the `cryptography` package; nothing here
is NM's own invention. The archive's `shared/store_sealing.py` was the guide (DR-019). Nothing is ever kept unlocked because locking
failed.
"""
from __future__ import annotations

import ctypes
import hashlib
import hmac
import os
import secrets
from contextlib import contextmanager
from pathlib import Path

from cryptography.exceptions import InvalidKey, InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

from nm.shared.failures import Failure

_FORM = b"\x01"
_NAME, _ONCE, _CHECK = 4, 12, 16


def password_hash(words: bytes, salt: bytes) -> str:
    return Argon2id(salt=salt, length=32, iterations=2, lanes=1, memory_cost=19 * 1024).derive_phc_encoded(words)


def verify_password(words: bytes, fingerprint: str) -> None:
    try:
        Argon2id.verify_phc_encoded(words, fingerprint)
    except InvalidKey:
        raise Failure("access.signin_failed", kind="EmailOrPassword") from None


class Key:
    """The store key. What it locks with and what it makes fingerprints with are two keys made from the one that is kept."""

    def __init__(self, secret: bytes):
        if len(secret) != 32:
            raise ValueError("a store key is 32 bytes")
        self._secret = secret
        self._cipher = AESGCM(self._made("lock"))
        self._printing = self._made("fingerprint")
        #: Written on everything this key locks, so that the wrong key is told apart from damage.
        self._name = self._made("name")[:_NAME]

    @classmethod
    def new(cls) -> Key:
        return cls(secrets.token_bytes(32))

    def __repr__(self) -> str:
        return "<a store key>"

    def _made(self, use: str) -> bytes:
        return hmac.digest(self._secret, f"NM {use}".encode(), "sha256")

    def lock(self, words: str, tied_to: str) -> bytes:
        """`tied_to` names the matter, the record and the field. It is not kept: it must be given again to unlock."""
        once = os.urandom(_ONCE)
        return _FORM + self._name + once + self._cipher.encrypt(once, words.encode("utf-8"), tied_to.encode("utf-8"))

    def unlock(self, locked: bytes, tied_to: str) -> str:
        if locked[:1] != _FORM or len(locked) < 1 + _NAME + _ONCE + _CHECK:
            raise Failure("store.file_damaged")
        name, once, rest = locked[1:1 + _NAME], locked[1 + _NAME:1 + _NAME + _ONCE], locked[1 + _NAME + _ONCE:]
        if name != self._name:
            raise Failure("store.key_missing")
        try:
            return self._cipher.decrypt(once, rest, tied_to.encode("utf-8")).decode("utf-8")
        except InvalidTag as error:
            raise Failure("store.file_damaged") from error

    def fingerprint(self, *parts: str) -> str:
        """A fingerprint that only this key can make, by which code finds a thing again without keeping what it is."""
        pieces = [part.encode("utf-8") for part in parts]
        return hmac.new(self._printing, b"".join(len(one).to_bytes(4, "big") + one for one in pieces), hashlib.sha256).hexdigest()


def issue_exclusion(key: Key, account: str):
    return issue_exclusion_for_ref(key.fingerprint("issue exclusion", account))

@contextmanager
def issue_exclusion_for_ref(reference: str):
    """Bounded installation-specific Windows account exclusion for issue and revocation.

    The actual transport owns it on the sending thread until its first write
    begins. An abandoned mutex holds the affected operation for reconciliation.
    """
    if len(reference) != 64 or any(one not in "0123456789abcdef" for one in reference):
        raise Failure("handover.refused")
    if os.name != "nt":
        raise Failure("store.busy", kind="PrivateTransportUnavailable")
    kernel = ctypes.windll.kernel32
    make = kernel.CreateMutexW
    make.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    make.restype = ctypes.c_void_p
    wait = kernel.WaitForSingleObject
    wait.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    wait.restype = ctypes.c_uint32
    release = kernel.ReleaseMutex
    release.argtypes = (ctypes.c_void_p,)
    release.restype = ctypes.c_int
    close = kernel.CloseHandle
    close.argtypes = (ctypes.c_void_p,)
    close.restype = ctypes.c_int
    handle = make(None, 0, "Local\\NM-private-" + reference)
    if not handle:
        raise Failure("store.busy")
    try:
        result = wait(handle, 2000)
        if result == 0x80:
            release(handle)
            raise Failure("records.unwritable", kind="AbandonedPrivateIssue")
        if result != 0:
            raise Failure("store.busy")
        try:
            yield
        finally:
            release(handle)
    finally:
        close(handle)


# ------------------------------------------------------------------------------------------- what is secret, as it is kept on the computer ---


class SecretMissing(Exception):
    """What was kept is not there, or this account cannot read it."""


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


_NEVER_ASK = 0x1


def _by_windows(what: str, given: bytes) -> bytes:
    """Windows' own protection of data for the signed-in account: `CryptProtectData`, and `CryptUnprotectData` to undo it."""
    held = ctypes.create_string_buffer(given, len(given))
    before, after = _Blob(len(given), ctypes.cast(held, ctypes.c_void_p)), _Blob()
    if not getattr(ctypes.windll.crypt32, what)(ctypes.byref(before), None, None, None, None, _NEVER_ASK, ctypes.byref(after)):
        raise SecretMissing("Windows would not do it")
    try:
        return ctypes.string_at(after.data, after.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(after.data))


def keep_secret(secret: bytes, path: Path) -> None:
    """Writes what is secret to a new file, protected by Windows for the account NM runs under."""
    protected = _by_windows("CryptProtectData", secret)
    with open(path, "xb") as file:
        file.write(protected)
        file.flush()
        os.fsync(file.fileno())


def find_secret(path: Path) -> bytes:
    try:
        return _by_windows("CryptUnprotectData", path.read_bytes())
    except OSError as error:
        raise SecretMissing("the file is not there") from error


def keep(key: Key, path: Path) -> None:
    """Writes the store key where NM finds it. It never takes another key's place."""
    keep_secret(key._secret, path)


def find(path: Path) -> Key:
    try:
        return Key(find_secret(path))
    except SecretMissing as error:
        raise Failure("store.key_missing") from error


def running_elevated() -> bool:
    """Whether this process holds administrator rights, which NM never needs (S17, service privilege). Asked of Windows here because this
    is the one place that speaks to Windows directly."""
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def bytes_in_pipe(fileno: int) -> int | None:
    """How many bytes wait in this piped input, read without waiting; None once the other end has closed it, or if it is not a pipe.
    Asked of Windows here because this is the one place that speaks to Windows directly (nm/shared/input_watch.py)."""
    import msvcrt
    from ctypes import wintypes
    peek = ctypes.WinDLL("kernel32", use_last_error=True).PeekNamedPipe
    peek.argtypes = (wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p)
    peek.restype = wintypes.BOOL
    waiting = wintypes.DWORD()
    if not peek(msvcrt.get_osfhandle(fileno), None, 0, None, ctypes.byref(waiting), None):
        return None
    return waiting.value
