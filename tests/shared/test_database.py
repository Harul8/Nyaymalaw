"""NM's database files (docs/03_design/data.md, sections 3 and 9; section 11, damaged and missing)."""
import sqlite3
import threading
import time

import pytest

from nm.shared.database import Database, Shape, StoreMistake, create
from nm.shared.failures import Failure
from nm.shared.locking import Key

SHAPE = Shape("things", 1, "CREATE TABLE thing (name TEXT NOT NULL PRIMARY KEY) STRICT;")


@pytest.fixture
def path(tmp_path):
    create(tmp_path / "things.db", SHAPE)
    return tmp_path / "things.db"


def names(database):
    with database.reading() as db:
        return [row["name"] for row in db.execute("SELECT name FROM thing ORDER BY name")]


def add(database, name):
    with database.writing() as db:
        db.execute("INSERT INTO thing VALUES (?)", (name,))


def code_of(call, *given, **named):
    with pytest.raises(Failure) as caught:
        call(*given, **named)
    return caught.value.code


def test_a_change_is_saved_whole_or_not_at_all(path):
    database = Database(path, SHAPE)
    with pytest.raises(KeyError), database.writing() as db:
        db.execute("INSERT INTO thing VALUES ('half')")
        raise KeyError
    add(database, "whole")
    assert names(database) == ["whole"]


def test_a_missing_file_is_never_made_again(path):
    path.unlink()
    assert code_of(Database, path, SHAPE) == "store.file_missing"
    assert not path.exists()


def test_a_file_that_is_there_is_never_written_over(path):
    add(Database(path, SHAPE), "kept")
    with pytest.raises(FileExistsError):
        create(path, SHAPE)
    assert names(Database(path, SHAPE)) == ["kept"] and [one.name for one in path.parent.glob("*.being-made")] == []


def test_a_half_made_file_is_never_found_in_its_place(tmp_path):
    with pytest.raises(sqlite3.Error):
        create(tmp_path / "things.db", Shape("things", 1, "CREATE TABLE a (x) ; CREATE TABLE a (x);"))
    assert not (tmp_path / "things.db").exists()


@pytest.mark.parametrize("other", [Shape("things", 2, SHAPE.tables), Shape("other", 1, SHAPE.tables),
                                   Shape("things", 1, SHAPE.tables + " CREATE TABLE more (x TEXT) STRICT;")])
def test_a_file_of_a_shape_this_code_does_not_know_is_not_opened(path, other):
    before = path.read_bytes()
    assert code_of(Database, path, other) == "store.version_unknown"
    assert path.read_bytes() == before


def test_an_empty_file_or_one_that_is_no_database_is_not_taken_for_a_new_store(path):
    path.write_bytes(b"")
    assert code_of(Database, path, SHAPE) == "store.version_unknown"
    path.write_bytes(b"this is no database at all, " * 100)
    assert code_of(Database, path, SHAPE) == "store.file_damaged"


def test_the_wrong_key_opens_nothing(tmp_path):
    create(tmp_path / "things.db", SHAPE, Key.new())
    assert code_of(Database, tmp_path / "things.db", SHAPE, key=Key.new()) == "store.key_missing"


def test_a_writer_waits_its_turn_and_past_the_bound_is_told_busy(path):
    first, second = Database(path, SHAPE), Database(path, SHAPE, wait_seconds=0.3)
    inside, go_on = threading.Event(), threading.Event()

    def hold():
        with first.writing() as db:
            db.execute("INSERT INTO thing VALUES ('first')")
            inside.set()
            go_on.wait(10)
    holding = threading.Thread(target=hold)
    holding.start()
    assert inside.wait(5)
    began = time.monotonic()
    assert code_of(add, second, "second") == "store.busy"
    assert 0.2 < time.monotonic() - began < 3
    assert names(second) == [], "a reader never waits for a writer, and sees only what was saved"
    threading.Timer(0.1, go_on.set).start()
    add(Database(path, SHAPE), "second")  # with the usual bound its turn comes, however slow the disk is
    holding.join()
    assert names(first) == ["first", "second"]


def test_a_mistake_in_nm_s_own_code_is_not_given_a_code(path):
    database = Database(path, SHAPE)
    add(database, "once")
    with pytest.raises(StoreMistake) as caught:
        add(database, "once")
    assert "once" not in str(caught.value)


def test_a_disk_that_cannot_take_more_is_said_to_be_so(path):
    database = Database(path, SHAPE)
    with pytest.raises(Failure) as caught, database.writing() as db:
        db.execute("PRAGMA max_page_count = 1")
        for number in range(10_000):
            db.execute("INSERT INTO thing VALUES (?)", (f"{number:0500}",))
    assert caught.value.code == "store.write_failed" and names(database) == []
