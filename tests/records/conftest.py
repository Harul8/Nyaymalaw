"""Keep source-store regressions and run the same H34/H35 checks on the restricted target."""
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import pytest

from nm import installation
from nm.records.book import Book
from nm.records.shape import SHAPE
from nm.shared.postgres import Postgres, Target


@dataclass
class Evidence:
    path: Path
    target: Target | None = None

    def rows(self, table):
        query = f"SELECT * FROM {table} ORDER BY rowid"
        if self.target:
            with closing(Postgres(self.target, SHAPE, None)) as store, store.reading() as db:
                return [dict(row) for row in db.execute(query)]
        with closing(sqlite3.connect(self.path / "records.db")) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(query)]

    def observed(self):
        if self.target:
            return repr(self.rows("event") + self.rows("outgoing")).encode()
        return (self.path / "records.db").read_bytes()


@pytest.fixture(params=["source", "target"])
def folder(request, tmp_path, monkeypatch):
    observation = Evidence(tmp_path / "data")
    installation.make_store(observation.path)
    if request.param == "target":
        observation.target = request.getfixturevalue("pg_stores").new("records", None)._target

        def opened(cls, program, path):
            assert path == observation.path
            return cls.on_target(program, observation.target, path)

        monkeypatch.setattr(Book, "in_folder", classmethod(opened))
    return observation
