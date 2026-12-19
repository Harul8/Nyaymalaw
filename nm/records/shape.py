"""The records file (docs/03_design/data.md, section 5.3). It is not locked: it holds no matter content, and has nowhere to put any."""
from pathlib import Path

from nm.shared.database import Database, Shape
from nm.shared.locking import Key
from nm.shared.failures import Failure

NAME = "records.db"

PREVIOUS_SHAPE = Shape("records", 3, """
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

OPERATING_TABLES = (
    """CREATE TABLE schedule (
         job TEXT PRIMARY KEY, first_due TEXT NOT NULL, interval_seconds INTEGER NOT NULL, grace_seconds INTEGER NOT NULL) STRICT""",
    """CREATE TABLE scheduled_work (
         job TEXT NOT NULL REFERENCES schedule(job), due TEXT NOT NULL, deadline TEXT NOT NULL,
         started TEXT, finished TEXT, receipt TEXT, detected TEXT, reason TEXT,
         alert_state TEXT NOT NULL DEFAULT 'pending' CHECK (alert_state IN ('pending','attempting','delivered','failed')),
         alert_at TEXT, PRIMARY KEY (job,due)) STRICT""",
    """CREATE TABLE worker_probe (
         worker TEXT PRIMARY KEY, at TEXT NOT NULL, build TEXT NOT NULL, working INTEGER NOT NULL CHECK (working IN (0,1))) STRICT""",
)
FOURTH_SHAPE = Shape("records", 4, PREVIOUS_SHAPE.tables + ";\n".join(OPERATING_TABLES) + ";\n")

# A surviving retry can lose its expired predecessor without reviving an original dispatch.
# Its trial's aggregate exposure keeps all future dispatch held.
COST_UPGRADE = (
    "ALTER TABLE evaluation_attempt ADD COLUMN previous_expired INTEGER NOT NULL DEFAULT 0 CHECK (previous_expired IN (0,1))",
    "ALTER TABLE evaluation_attempt ADD COLUMN projected INTEGER NOT NULL DEFAULT 0 CHECK (projected IN (0,1))",
    "DROP INDEX evaluation_first",
    "CREATE UNIQUE INDEX evaluation_first ON evaluation_attempt (trial,turn,step) WHERE previous IS NULL AND previous_expired=0",
    "CREATE INDEX evaluation_pending_projection ON evaluation_attempt (projected,at)",
    "CREATE INDEX evaluation_expiry ON evaluation_attempt (at)",
    "CREATE INDEX outgoing_expiry ON outgoing (at)",
    """CREATE TABLE evaluation_retired (
         trial TEXT PRIMARY KEY, exposure INTEGER NOT NULL CHECK (exposure>=0),
         unresolved INTEGER NOT NULL CHECK (unresolved>=0)) STRICT""",
    """CREATE TABLE actual_reconciliation_hold (
         singleton INTEGER PRIMARY KEY CHECK (singleton=1)) STRICT""",
)
FIFTH_SHAPE = Shape("records", 5, FOURTH_SHAPE.tables + ";\n".join(COST_UPGRADE) + ";\n")
DIAGNOSTIC_DENIAL = """CREATE TABLE diagnostic_denial (
    fingerprint TEXT PRIMARY KEY, receipt TEXT NOT NULL) STRICT"""
SHAPE = Shape("records", 6, FIFTH_SHAPE.tables + DIAGNOSTIC_DENIAL + ";\n")


def upgrade(folder: Path, key: Key | None = None) -> bool:
    """Explicit records-only conversion. Original occurrences and clocks are left intact."""
    changed = False
    try:
        changed = Database.upgrade(folder / NAME, PREVIOUS_SHAPE, FOURTH_SHAPE, OPERATING_TABLES, key=key)
    except Failure as later:
        if later.code != "store.version_unknown":
            raise
    try:
        changed = Database.upgrade(folder / NAME, FOURTH_SHAPE, FIFTH_SHAPE, COST_UPGRADE, key=key) or changed
    except Failure as later:
        if later.code != "store.version_unknown":
            raise
    return Database.upgrade(folder / NAME, FIFTH_SHAPE, SHAPE, (DIAGNOSTIC_DENIAL,), key=key) or changed
