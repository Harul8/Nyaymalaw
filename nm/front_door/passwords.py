"""One-way passwords for the front door (part 2, section 5).

The archive's per-credential parameters and equal-cost dummy check are from
Archived/nm/arrive/advocate_contracts.py (DR-019).
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets

from nm.shared import locking
from nm.shared.failures import Failure

SHORTEST, LONGEST = 6, 12  # the owner's choice (DR-033)
_COMMON = frozenset("""
123456 1234567 12345678 123456789 1234567890 654321 987654321 0123456789 123qwe 123abc 1q2w3e 1q2w3e4r 1qaz2wsx
password password1 password12 password123 passw0rd p@ssw0rd p@ssword qwerty qwerty1 qwerty12 qwerty123 qwertyuiop
asdfgh asdfghjkl zxcvbnm abc123 abcd1234 abcdef abcdefgh iloveyou letmein welcome welcome1 welcome123 admin123
administrator monkey dragon master shadow sunshine princess football baseball superman batman trustno1
secret secret123 changeme computer internet login123 india123 bharat mumbai delhi hyderabad nyaymalaw lawyer
advocate advocate1 advocate123 legal123 court123 justice
password1234 password12345 password123456 password123456789 passwordpassword
123456789012 1234567890123 1234567890123456 123456789123 123456123456 1234567812345678
qwertyuiop12 qwerty123456 qwertyuiop123 qwertyuiop123456 qwertyuiopasdfgh
abcd1234abcd abcdef123456 abcdefghijkl abcdefghijklmnop administrator admin12345678
changeme1234 changemeplease iloveyou1234 letmein123456 welcome12345 welcome123456
correcthorsebatterystaple nyaymalaw123 nyaymalaw1234 mypassword123 passw0rd1234
""".split())
_OLD_PARAMETERS = {"n": 2**14, "r": 8, "p": 1}


def check(password: str, email: str, name: str = "") -> None:
    if not SHORTEST <= len(password) <= LONGEST:
        raise Failure("access.password_weak", kind="Length")
    plain = password.strip().casefold()
    if (not plain or plain in _COMMON or plain in {email.casefold(), email.split("@")[0].casefold(), name.strip().casefold()}
            or re.fullmatch(r"(.{1,4})\1+", plain)):
        raise Failure("access.password_weak", kind="Common")


def make(password: str) -> str:
    return locking.password_hash(password.encode(), secrets.token_bytes(16))


def legacy(row: dict) -> str:
    """Accept only the legacy format NM used. Arbitrary cost parameters are never run."""
    if row["algorithm"] != "scrypt" or any(row.get(name, value) != value for name, value in _OLD_PARAMETERS.items()):
        raise ValueError("unsupported legacy credential")
    salt, result = row["salt"], row["hash"]
    if not re.fullmatch(r"[a-f0-9]{32}", salt) or not re.fullmatch(r"[a-f0-9]{64}", result):
        raise ValueError("invalid legacy credential")
    return f"scrypt:{salt}:{result}"


def old(credential: str) -> bool:
    return credential.startswith("scrypt:")


def matches(password: str, credential: str | None) -> bool:
    """Pay for a password check even when the address has no password."""
    words = password.encode()
    if credential and old(credential):
        _, salt, expected = credential.split(":")
        locking.password_hash(words, b"\0" * 16)
        return hmac.compare_digest(_scrypt(words, bytes.fromhex(salt)), bytes.fromhex(expected))
    _scrypt(words, b"\0" * 16)
    if not credential:
        locking.password_hash(words, b"\0" * 16)
        return False
    locking.verify_password(words, credential)
    return True


def _scrypt(words: bytes, salt: bytes) -> bytes:
    return hashlib.scrypt(words, salt=salt, **_OLD_PARAMETERS, dklen=32)
