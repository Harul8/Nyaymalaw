"""What the matter store leaves on the disk (docs/03_design/data.md, section 11)."""
import sqlite3

import pytest

from nm import installation, matter_store, records
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key

#: In English and in Telugu, as an advocate might write it. Nobody has written either anywhere else.
PHRASES = ("the turmeric godown at Vanaparthi crossroads", "\u0c35\u0c28\u0c2a\u0c30\u0c4d\u0c24\u0c3f \u0c2a\u0c38\u0c41\u0c2a\u0c41 \u0c17\u0c3f\u0c21\u0c4d\u0c21\u0c02\u0c17\u0c3f")


def a_whole_matter(store):
    account = identifiers.new("user")
    sent = store.send(expected_revision=0, account=account, matter="new", words=" / ".join(PHRASES), request=identifiers.new("request"))
    about = {"account": account, "matter": sent["matter"]}
    store.name_dispute(**about, name=f"Who owns {PHRASES[0]}?")
    store.give_out(**about, library="acts 1", passages=[{"kind": "P", "document": "TRANSFER_54", "points_to": PHRASES[0], "words": PHRASES[1]}])
    return account, sent


def everything_in(folder):
    return {path.name: path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def found(folder, phrase):
    ways = [phrase.encode(way) for way in ("utf-8", "utf-16-le", "utf-16-be")] + [ascii(phrase)[1:-1].encode()]
    return [name for name, held in everything_in(folder).items() if any(way in held for way in ways)]


def test_a_made_up_phrase_is_found_nowhere_on_the_disk(folder, real):
    records.open_book("worker", folder)
    try:
        account, sent = a_whole_matter(real)
        with pytest.raises(Failure):  # a call that fails while it carries the phrase
            real.send(expected_revision=1, account=account, matter=sent["matter"], words=PHRASES[0], answers=PHRASES[0], request=identifiers.new("request"))
        assert set(everything_in(folder)) >= {"matters.db", "matters.db-wal", "records.db", "records.db-wal"}, "looked at while NM is at work"
        assert [found(folder, phrase) for phrase in PHRASES] == [[], []]
    finally:
        records.close()
        real.close()
    assert [found(folder, phrase) for phrase in PHRASES] == [[], []]


def test_the_search_would_have_found_it(folder):
    (folder / "left.txt").write_text(PHRASES[1], encoding="utf-8")
    assert found(folder, PHRASES[1]) == ["left.txt"]


def test_without_the_key_the_file_shows_no_word_of_the_matter(folder, real):
    _, sent = a_whole_matter(real)
    real.close()
    with sqlite3.connect(folder / "matters.db") as db:  # as anyone could who had a copy of it
        rows = [row for table in ("matter", "entry", "passage", "dispute") for row in db.execute(f"SELECT * FROM {table}")]
    db.close()
    assert len(rows) == 4 and sent["matter"] in repr(rows) and not any(word in repr(rows) for word in ("turmeric", "godown", "Property"))
    with pytest.raises(Failure) as caught:
        matter_store.open_store(folder, Key.new())
    assert caught.value.code == "store.key_missing"


def test_a_saved_entry_is_never_changed_not_even_in_the_database_itself(folder, real):
    _, sent = a_whole_matter(real)
    with sqlite3.connect(folder / "matters.db") as db:
        for change in ("UPDATE entry SET at = 'x'", "DELETE FROM entry", "UPDATE entry SET words = x'00'"):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(change)
        db.execute("UPDATE matter SET state = 'deleted'")
        db.execute("DELETE FROM inbox")
        assert db.execute("DELETE FROM entry").rowcount == 1
        db.rollback()
    db.close()


def test_a_damaged_field_is_found_when_it_is_read(folder, real):
    account, sent = a_whole_matter(real)
    with sqlite3.connect(folder / "matters.db") as db:
        locked, = db.execute("SELECT name FROM dispute").fetchone()
        db.execute("UPDATE dispute SET name = ?", (locked[:-1] + bytes([locked[-1] ^ 1]),))
    db.close()
    with pytest.raises(Failure) as caught:
        real.disputes(account=account, matter=sent["matter"])
    assert caught.value.code == "store.file_damaged"


def test_the_installation_makes_a_store_only_where_there_is_none(folder, tmp_path, monkeypatch):
    before = everything_in(folder)
    with pytest.raises(installation.WrongPlace):
        installation.make_store(folder)
    assert everything_in(folder) == before
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "AppData" / "Local"))
    for place in (tmp_path / "OneDrive - Personal" / "NM-data", tmp_path / "AppData" / "Local" / "NM-data"):
        with pytest.raises(installation.WrongPlace):
            installation.check_place(place)
    installation.check_place(tmp_path / "NM-data")
