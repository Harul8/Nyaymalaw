"""Records (docs/03_design/part-12-records.md, section 7)."""
import json
import sqlite3
from contextlib import closing

import pytest

from nm import installation, records
from nm.records.book import Book
from nm.records.cards import H34, H35
from nm.shared import identifiers
from nm.shared.failures import Failure


@pytest.fixture
def folder(tmp_path):
    installation.make_store(tmp_path / "data")
    return tmp_path / "data"


@pytest.fixture
def book(folder):
    one = Book.in_folder("worker", folder)
    yield one
    one.close()


def kept(folder, table="event"):
    with closing(sqlite3.connect(folder / "records.db")) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")]


def an_event(book, **more):
    event = identifiers.new("event")
    book.event(**({"event": event, "edge": "end", "belongs_to": book.run, "step": "run", "part": "worker", "outcome": "done"} | more))
    return event


def test_a_step_records_its_start_with_its_bound_and_its_end_with_what_it_learned(folder, book):
    turn = identifiers.new("turn")
    with book.step(identifiers.step_name(turn, "lead", 1), part="engine", bound=600, belongs_to=turn, agent="lead") as one:
        one.ends(tokens_in=1200, tokens_out=90, cost=2100, labels=["D3.12", "P5"])
    start, end = kept(folder)
    assert (start["edge"], start["bound"], start["outcome"]) == ("start", 600, None)
    assert (end["edge"], end["outcome"], end["cost"], end["labels"]) == ("end", "done", 2100, "D3.12 P5")
    assert start["event"] == end["event"] == one.event and start["belongs_to"] == turn and end["took"] >= 0
    assert start["at"].endswith("+05:30")


def test_a_step_that_fails_ends_with_its_code_and_passes_the_error_on(folder, book):
    for error, expected in ((Failure("store.busy"), ("failed", "store.busy", "Failure")),
                            (Failure("access.not_yours", kind="AnotherAccounts"), ("refused", "access.not_yours", "AnotherAccounts")),
                            (ValueError("the sale deed of Plot 14"), ("failed", "unclassified", "ValueError"))):
        with pytest.raises(type(error)), book.step("H3 send", part="matter store", bound=1):
            raise error
        end = kept(folder)[-1]
        assert (end["outcome"], end["code"], end["error"]) == expected and end["place"].startswith("tests/records/test_records.py:")
    assert "Plot" not in repr(kept(folder))


def test_a_look_for_news_is_recorded_only_when_there_is_some_or_when_it_fails(folder, book):
    """DR-025."""
    with book.look("H48 waiting", part="matter store"):
        pass
    assert kept(folder) == []
    with book.look("H48 waiting", part="matter store") as one:
        one.ends(outcome="done")
    with pytest.raises(Failure), book.look("H48 waiting", part="matter store"):
        raise Failure("store.busy")
    assert [(row["edge"], row["step"], row["outcome"], row["code"]) for row in kept(folder)] == [
        ("end", "H48 waiting", "done", None), ("end", "H48 waiting", "failed", "store.busy")]


@pytest.mark.parametrize("card", [H34, H35])
def test_no_field_of_a_record_has_room_for_words(card):
    for name, field in card.tasks["write"].takes.items():
        assert field.kind.strict, name
        for words in ("the sale deed of Plot 14", "Ramaiah v. Laxmi", "turmeric; godown", "వనపర్తి"):
            assert field.kind.problem(words) and field.kind.problem([words]), f"{name} takes {words!r}"


def test_an_event_that_does_not_fit_is_refused(book):
    with pytest.raises(Failure) as caught:
        an_event(book, step="reading the sale deed")
    assert (caught.value.code, caught.value.field) == ("handover.refused", "step")


def test_what_left_nm_has_a_line_of_its_own(folder, book):
    number = book.outgoing(belongs_to=book.run, step="run", processor="openai", material="matter text", size=5120, sources=["D1.1", "M1"],
                           outcome="done", their_number="req_123")["number"]
    assert [(row["number"], row["sources"], row["size"]) for row in kept(folder, "outgoing")] == [(number, "D1.1 M1", 5120)]


def test_when_the_records_cannot_be_written_the_work_goes_on_and_no_line_is_lost_or_doubled(folder, book, capsys):
    """F23: the file is out of reach for a while, as when the disk is full."""
    before = an_event(book)
    writing, book._database.writing = book._database.writing, _cannot
    apart = [an_event(book) for _ in range(3)]
    emergency = folder / "records-emergency-worker.jsonl"
    lines = [json.loads(line)["row"] for line in emergency.read_text(encoding="utf-8").splitlines()]
    assert [line["event"] for line in lines[1:]] == apart and lines[0]["code"] == "records.unwritable"
    assert "FAILED records.unwritable (store.write_failed)" in capsys.readouterr().err
    book._database.writing = writing
    after = an_event(book)
    rows = [row["event"] for row in kept(folder)]
    assert rows == [before, lines[0]["event"], *apart, after] and not emergency.exists()
    assert "4 lines have moved across" in capsys.readouterr().err


def _cannot():
    raise Failure("store.write_failed")


def test_a_crash_while_lines_move_across_doubles_none(folder, book, monkeypatch):
    writing, book._database.writing = book._database.writing, _cannot
    apart = an_event(book)
    book._database.writing = writing
    emergency = folder / "records-emergency-worker.jsonl"
    held = emergency.read_bytes()
    an_event(book)
    emergency.write_bytes(held + b'{"table": "event", "row": {"ev')  # as if the program had died before it emptied the file
    again = Book.in_folder("worker", folder)
    last = an_event(again)
    again.close()
    rows = [row["event"] for row in kept(folder)]
    assert rows.count(apart) == 1 and rows[-1] == last and len(rows) == len(set(rows)) == 4


def test_a_line_cut_off_by_a_crash_does_not_spoil_the_next(folder, book):
    emergency = folder / "records-emergency-worker.jsonl"
    emergency.write_bytes(b'{"table": "event", "row": {"ev')
    writing, book._database.writing = book._database.writing, _cannot
    apart = an_event(book)
    book._database.writing = writing
    last = an_event(book)
    assert [row["event"] for row in kept(folder)][1:] == [apart, last]


def test_each_program_has_an_emergency_file_of_its_own(folder):
    names = []
    for program in ("worker", "web server"):
        one = Book.in_folder(program, folder)
        one._database.writing = _cannot
        an_event(one)
        one.close()
    names = sorted(path.name for path in folder.glob("records-emergency*"))
    assert names == ["records-emergency-web-server.jsonl", "records-emergency-worker.jsonl"]


def test_a_program_records_through_the_book_it_opened(folder, capsys):
    records.open_book("worker", folder)
    try:
        records.record_failure(ValueError("the sale deed of Plot 14"), part="worker")
    finally:
        records.close()
    assert [(row["code"], row["part"], row["belongs_to"][:4]) for row in kept(folder)] == [("unclassified", "worker", "job-")]
    assert "Plot" not in capsys.readouterr().err
    records.record_failure(ValueError("after it closed"), part="worker")
    assert len(kept(folder)) == 1 and "FAILED unclassified" in capsys.readouterr().err
