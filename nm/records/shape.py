"""The records file (docs/03_design/data.md, section 5.3). It is not locked: it holds no matter content, and has nowhere to put any."""
from nm.shared.database import Shape

NAME = "records.db"

SHAPE = Shape("records", 3, """
CREATE TABLE event (
  event TEXT NOT NULL, edge TEXT NOT NULL CHECK (edge IN ('start', 'end')), at TEXT NOT NULL,
  belongs_to TEXT NOT NULL, step TEXT NOT NULL, part TEXT NOT NULL, agent TEXT, model TEXT, instructions TEXT,
  bound INTEGER, outcome TEXT, code TEXT, tokens_in INTEGER, tokens_out INTEGER, cost INTEGER, took INTEGER,
  account TEXT, matter TEXT, labels TEXT, error TEXT, place TEXT, code_version TEXT NOT NULL,
  PRIMARY KEY (event, edge)) STRICT;
CREATE INDEX event_of ON event (belongs_to, at);
CREATE INDEX event_at ON event (at);
CREATE TABLE outgoing (
  number TEXT NOT NULL PRIMARY KEY, at TEXT NOT NULL, belongs_to TEXT NOT NULL, step TEXT NOT NULL, processor TEXT NOT NULL,
  material TEXT NOT NULL, size INTEGER NOT NULL, sources TEXT, instructions TEXT, their_number TEXT, outcome TEXT NOT NULL,
  code TEXT, code_version TEXT NOT NULL) STRICT;
CREATE INDEX outgoing_at ON outgoing (at);
CREATE TABLE evaluation_setting (
  trial TEXT NOT NULL, role TEXT NOT NULL, revision INTEGER NOT NULL,
  digest TEXT NOT NULL, manifest TEXT NOT NULL, state TEXT NOT NULL,
  proof TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (trial,role,revision)) STRICT;
CREATE TABLE evaluation_attempt (
  id TEXT PRIMARY KEY NOT NULL REFERENCES outgoing(number), trial TEXT NOT NULL, role TEXT NOT NULL,
  revision INTEGER NOT NULL, digest TEXT NOT NULL, account TEXT NOT NULL, matter TEXT NOT NULL,
  turn TEXT NOT NULL, step TEXT NOT NULL, input_fingerprint TEXT NOT NULL,
  price TEXT NOT NULL, unit_rate INTEGER NOT NULL, maximum INTEGER NOT NULL,
  at TEXT NOT NULL, final_by TEXT NOT NULL, billing_state TEXT NOT NULL DEFAULT 'pending', conflict TEXT,
  dispatch_state TEXT NOT NULL DEFAULT 'reserved' CHECK (dispatch_state IN ('reserved','started','prevented')),
  previous TEXT UNIQUE REFERENCES evaluation_attempt(id),
  FOREIGN KEY (trial,role,revision) REFERENCES evaluation_setting(trial,role,revision)) STRICT;
CREATE UNIQUE INDEX evaluation_first ON evaluation_attempt (trial,turn,step) WHERE previous IS NULL;
CREATE TABLE evaluation_charge (
  attempt TEXT NOT NULL REFERENCES evaluation_attempt(id), revision INTEGER NOT NULL,
  receipt TEXT NOT NULL, units INTEGER NOT NULL, amount INTEGER NOT NULL, final INTEGER NOT NULL CHECK (final IN (0,1)),
  at TEXT NOT NULL, PRIMARY KEY (attempt,revision), UNIQUE (attempt,receipt)) STRICT;
CREATE TABLE evaluation_retry (
  previous TEXT NOT NULL REFERENCES evaluation_attempt(id), revision INTEGER NOT NULL, at TEXT NOT NULL,
  PRIMARY KEY (previous,revision)) STRICT;
""")
