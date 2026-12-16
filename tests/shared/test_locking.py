"""Locking (docs/03_design/data.md, section 4)."""
import pytest

from nm.shared import locking
from nm.shared.failures import Failure
from nm.shared.locking import Key

WORDS = "The sale deed of Plot 14 \u0c38\u0c47\u0c32\u0c4d \u0926\u0938\u094d\u0924\u093e\u0935\u0947\u091c\u093c"


def code_of(call, *given):
    with pytest.raises(Failure) as caught:
        call(*given)
    return caught.value.code


def test_what_is_locked_is_unreadable_and_comes_back_whole():
    key = Key.new()
    locked = key.lock(WORDS, "matter-a/entry/1/words")
    assert b"Plot" not in locked and key.unlock(locked, "matter-a/entry/1/words") == WORDS
    assert key.lock(WORDS, "matter-a/entry/1/words") != locked, "the same words twice must not look the same"


def test_a_locked_field_cannot_be_read_as_part_of_another_matter_or_field():
    key = Key.new()
    locked = key.lock(WORDS, "matter-a/entry/1/words")
    for other in ("matter-b/entry/1/words", "matter-a/entry/2/words", "matter-a/entry/1/name"):
        assert code_of(key.unlock, locked, other) == "store.file_damaged"


def test_any_damage_is_found_and_never_misread():
    key = Key.new()
    locked = key.lock("ab", "x")
    for place in range(len(locked)):
        for changed in (locked[:place] + bytes([locked[place] ^ 1]) + locked[place + 1:], locked[:place]):
            assert code_of(key.unlock, changed, "x") in ("store.file_damaged", "store.key_missing")


def test_the_wrong_key_is_told_apart_from_damage():
    assert code_of(Key.new().unlock, Key.new().lock(WORDS, "x"), "x") == "store.key_missing"


def test_a_fingerprint_is_the_same_each_time_and_only_for_the_one_key():
    key = Key.new()
    assert key.fingerprint("a", "bc") == key.fingerprint("a", "bc")
    assert len({key.fingerprint("a", "bc"), key.fingerprint("ab", "c"), Key.new().fingerprint("a", "bc")}) == 3


def test_the_key_is_kept_protected_by_windows_and_never_written_over(tmp_path):
    key, path = Key.new(), tmp_path / "store.key"
    locking.keep(key, path)
    assert key._secret not in path.read_bytes()
    assert locking.find(path).unlock(key.lock(WORDS, "x"), "x") == WORDS
    with pytest.raises(FileExistsError):
        locking.keep(Key.new(), path)


def test_a_key_that_is_gone_or_spoilt_is_missing(tmp_path):
    path = tmp_path / "store.key"
    assert code_of(locking.find, path) == "store.key_missing"
    path.write_bytes(b"not a key")
    assert code_of(locking.find, path) == "store.key_missing"


def test_the_key_is_never_shown():
    key = Key.new()
    assert key._secret.hex() not in repr(key) and repr(key._secret) not in repr(key)
