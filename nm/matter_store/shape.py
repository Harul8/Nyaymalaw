"""The matters file (docs/03_design/data.md, section 5.1). Only the matter store opens it.

A column that holds matter content is a BLOB, and is locked (nm/shared/locking.py). Everything else is an identifier, a time, a status, a
code, a number, a label or a fingerprint.

While NM is being built, the tables grow with each slice, and a store made by an earlier slice is made again. From the first real
matter on, a change to them comes with a step that converts (data.md, section 9).
"""
from nm.shared.database import Shape

NAME = "matters.db"

SHAPE = Shape("matters", 1, """
CREATE TABLE matter (
  id TEXT NOT NULL PRIMARY KEY, account TEXT NOT NULL, title BLOB, began TEXT NOT NULL, last_message TEXT NOT NULL,
  last_opened TEXT, changes INTEGER NOT NULL DEFAULT 0,
  state TEXT NOT NULL CHECK (state IN ('current', 'archived', 'deleted')), stamp TEXT NOT NULL) STRICT;
CREATE INDEX matter_of ON matter (account, state, last_message);

CREATE TABLE entry (
  matter TEXT NOT NULL REFERENCES matter, number INTEGER NOT NULL, id TEXT NOT NULL UNIQUE,
  whose TEXT NOT NULL CHECK (whose IN ('message', 'reply', 'question')), words BLOB NOT NULL, at TEXT NOT NULL,
  turn TEXT NOT NULL, answers INTEGER, step TEXT, change INTEGER NOT NULL, stamp TEXT NOT NULL,
  PRIMARY KEY (matter, number)) STRICT;
CREATE TRIGGER entry_never_changes BEFORE UPDATE ON entry
  BEGIN SELECT RAISE (ABORT, 'a saved entry never changes'); END;
CREATE TRIGGER entry_goes_only_with_its_matter BEFORE DELETE ON entry
  WHEN (SELECT state FROM matter WHERE id = OLD.matter) IS NOT 'deleted'
  BEGIN SELECT RAISE (ABORT, 'a saved entry goes only with its matter'); END;

CREATE TABLE turn (
  id TEXT NOT NULL PRIMARY KEY, matter TEXT NOT NULL REFERENCES matter, account TEXT NOT NULL, entry INTEGER NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('waiting', 'running', 'paused', 'stopped', 'done')), code TEXT,
  queued TEXT NOT NULL, in_line INTEGER NOT NULL, started TEXT, ended TEXT, stopped TEXT,
  worker TEXT, hold INTEGER NOT NULL DEFAULT 0, held_until TEXT,
  calls INTEGER NOT NULL DEFAULT 0, cost INTEGER NOT NULL DEFAULT 0, ran INTEGER NOT NULL DEFAULT 0,
  rounds INTEGER NOT NULL DEFAULT 0, total_cost INTEGER NOT NULL DEFAULT 0, change INTEGER NOT NULL, stamp TEXT NOT NULL) STRICT;
CREATE UNIQUE INDEX one_open_turn ON turn (matter) WHERE state <> 'done';
CREATE INDEX line ON turn (state, in_line);

CREATE TABLE inbox (
  matter TEXT NOT NULL, entry INTEGER NOT NULL, turn TEXT NOT NULL REFERENCES turn, step TEXT,
  PRIMARY KEY (matter, entry), FOREIGN KEY (matter, entry) REFERENCES entry (matter, number)) STRICT;

CREATE TABLE passage (
  matter TEXT NOT NULL REFERENCES matter, kind TEXT NOT NULL CHECK (kind IN ('P', 'J')), number INTEGER NOT NULL,
  place TEXT NOT NULL, source TEXT NOT NULL, document TEXT NOT NULL, points_to BLOB NOT NULL, words BLOB NOT NULL,
  library TEXT NOT NULL, at TEXT NOT NULL, stamp TEXT NOT NULL,
  PRIMARY KEY (matter, kind, number, place), UNIQUE (matter, kind, source)) STRICT;

CREATE TABLE dispute (
  matter TEXT NOT NULL REFERENCES matter, number INTEGER NOT NULL, version INTEGER NOT NULL, name BLOB NOT NULL,
  named TEXT NOT NULL, standing BLOB, reply INTEGER, state TEXT NOT NULL CHECK (state IN ('proposed', 'current', 'removed')),
  at TEXT NOT NULL, stamp TEXT NOT NULL, PRIMARY KEY (matter, number, version)) STRICT;

CREATE TABLE shown (
  matter TEXT NOT NULL REFERENCES matter, label TEXT NOT NULL, turn TEXT NOT NULL REFERENCES turn, step TEXT NOT NULL,
  at TEXT NOT NULL, PRIMARY KEY (matter, label, turn, step)) STRICT;

CREATE TABLE request (
  account TEXT NOT NULL, number TEXT NOT NULL, card TEXT NOT NULL, answer TEXT NOT NULL, at TEXT NOT NULL,
  PRIMARY KEY (account, number)) STRICT;
""")
