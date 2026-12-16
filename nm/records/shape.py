"""The records file (docs/03_design/data.md, section 5.3). It is not locked: it holds no matter content, and has nowhere to put any."""
from nm.shared.database import Shape

NAME = "records.db"

SHAPE = Shape("records", 1, """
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
""")
