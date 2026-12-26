"""The matters file (docs/03_design/data.md, section 5.1). Only the matter store opens it.

A column that holds matter content is a BLOB, and is locked (nm/shared/locking.py). Everything else is an identifier, a time, a status, a
code, a number, a label or a fingerprint.

While NM is being built, the tables grow with each slice, and a store made by an earlier slice is made again. From the first real
matter on, a change to them comes with a step that converts (data.md, section 9).
"""
from nm.shared.database import Shape

NAME = "matters.db"

PRIOR_SHAPE = Shape("matters", 6, """
CREATE TABLE matter (
  id TEXT NOT NULL PRIMARY KEY, account TEXT NOT NULL, title BLOB, began TEXT NOT NULL, last_message TEXT NOT NULL,
  last_opened TEXT, changes INTEGER NOT NULL DEFAULT 0, seen INTEGER NOT NULL DEFAULT 0,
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

CREATE TABLE reply (
  matter TEXT NOT NULL, number INTEGER NOT NULL, form TEXT NOT NULL, instructions TEXT NOT NULL, models TEXT NOT NULL, library TEXT,
  stamp TEXT NOT NULL, projection BLOB, PRIMARY KEY (matter, number), FOREIGN KEY (matter, number) REFERENCES entry (matter, number)) STRICT;

CREATE TABLE checked_answer (
  matter TEXT NOT NULL, question INTEGER NOT NULL, answer INTEGER NOT NULL, reply INTEGER NOT NULL,
  PRIMARY KEY (matter, question), FOREIGN KEY (matter, question) REFERENCES entry (matter, number),
  FOREIGN KEY (matter, answer) REFERENCES entry (matter, number), FOREIGN KEY (matter, reply) REFERENCES reply (matter, number)) STRICT;

CREATE TABLE turn (
  id TEXT NOT NULL PRIMARY KEY, matter TEXT NOT NULL REFERENCES matter, account TEXT NOT NULL, entry INTEGER NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('waiting', 'running', 'paused', 'stopped', 'done')), code TEXT,
  queued TEXT NOT NULL, in_line INTEGER NOT NULL, started TEXT, ended TEXT, stopped TEXT,
  worker TEXT, hold INTEGER NOT NULL DEFAULT 0, held_until TEXT,
  calls INTEGER NOT NULL DEFAULT 0, cost INTEGER NOT NULL DEFAULT 0, ran INTEGER NOT NULL DEFAULT 0,
  rounds INTEGER NOT NULL DEFAULT 0, total_cost INTEGER NOT NULL DEFAULT 0, change INTEGER NOT NULL, stamp TEXT NOT NULL) STRICT;
CREATE UNIQUE INDEX one_open_turn ON turn (matter) WHERE state <> 'done';
CREATE INDEX line ON turn (state, in_line);

CREATE TABLE step (
  turn TEXT NOT NULL REFERENCES turn, name TEXT NOT NULL, matter TEXT NOT NULL REFERENCES matter, attempt INTEGER NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('started', 'done', 'failed')), code TEXT, produced BLOB, working BLOB, instructions TEXT, model TEXT,
  tokens_in INTEGER NOT NULL DEFAULT 0, tokens_out INTEGER NOT NULL DEFAULT 0, cost INTEGER NOT NULL DEFAULT 0,
  began TEXT NOT NULL, ended TEXT, stamp TEXT NOT NULL, PRIMARY KEY (turn, name)) STRICT;

CREATE TABLE progress (
  matter TEXT NOT NULL REFERENCES matter, change INTEGER NOT NULL, turn TEXT NOT NULL REFERENCES turn, event TEXT, words BLOB NOT NULL,
  at TEXT NOT NULL, stamp TEXT NOT NULL, PRIMARY KEY (matter, change)) STRICT;

CREATE TABLE inbox (
  matter TEXT NOT NULL, entry INTEGER NOT NULL, turn TEXT NOT NULL REFERENCES turn, step TEXT,
  PRIMARY KEY (matter, entry), FOREIGN KEY (matter, entry) REFERENCES entry (matter, number)) STRICT;

CREATE TABLE recovery_revision (
  matter TEXT NOT NULL REFERENCES matter, revision INTEGER NOT NULL, entry_id TEXT NOT NULL,
  original_request TEXT NOT NULL, accepted_at TEXT NOT NULL, answers TEXT, digest TEXT NOT NULL, proof TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('missing', 'resupplied')), observed_at TEXT NOT NULL, resupplied_at TEXT,
  PRIMARY KEY (matter, revision), UNIQUE (matter, original_request)) STRICT;
CREATE UNIQUE INDEX one_missing_recovery_revision ON recovery_revision(matter) WHERE state='missing';

CREATE TABLE passage (
  matter TEXT NOT NULL REFERENCES matter, kind TEXT NOT NULL CHECK (kind IN ('P', 'J', 'C', 'S')), number INTEGER NOT NULL,
  place TEXT NOT NULL, source TEXT NOT NULL, document TEXT NOT NULL, held_as BLOB NOT NULL, points_to BLOB NOT NULL,
  words BLOB NOT NULL, library TEXT NOT NULL, at TEXT NOT NULL, stamp TEXT NOT NULL,
  qualified_review TEXT CHECK (kind='S' OR qualified_review IS NULL),
  PRIMARY KEY (matter, kind, number, place), UNIQUE (matter, kind, source)) STRICT;

CREATE TABLE dispute (
  matter TEXT NOT NULL REFERENCES matter, number INTEGER NOT NULL, version INTEGER NOT NULL, name BLOB NOT NULL,
  named TEXT NOT NULL, standing BLOB, reply INTEGER, state TEXT NOT NULL CHECK (state IN ('proposed', 'current', 'removed')),
  at TEXT NOT NULL, stamp TEXT NOT NULL, priority INTEGER CHECK (priority IS NULL OR priority > 0), PRIMARY KEY (matter, number, version)) STRICT;

CREATE TABLE shown (
  matter TEXT NOT NULL REFERENCES matter, label TEXT NOT NULL, turn TEXT NOT NULL REFERENCES turn, step TEXT NOT NULL,
  at TEXT NOT NULL, PRIMARY KEY (matter, label, turn, step)) STRICT;

CREATE TABLE paper_intake (
  id TEXT PRIMARY KEY NOT NULL, account TEXT NOT NULL, matter TEXT NOT NULL,
  state TEXT NOT NULL, expires TEXT NOT NULL, packet BLOB, binding TEXT NOT NULL,
  bundle TEXT NOT NULL, ordinal INTEGER NOT NULL, order_no INTEGER,
  UNIQUE(bundle,ordinal), UNIQUE(matter,order_no)) STRICT;
CREATE INDEX intake_owner ON paper_intake (account, matter, state);

CREATE TABLE browser_view (
  browser TEXT PRIMARY KEY NOT NULL, account TEXT NOT NULL, matter TEXT NOT NULL,
  view TEXT NOT NULL UNIQUE, generation INTEGER NOT NULL, operation TEXT NOT NULL,
  expires TEXT NOT NULL) STRICT;

CREATE TABLE request (
  account TEXT NOT NULL, number TEXT NOT NULL, card TEXT NOT NULL, answer TEXT NOT NULL, at TEXT NOT NULL,
  PRIMARY KEY (account, number)) STRICT;
CREATE TABLE review_assessment (
  receipt TEXT NOT NULL PRIMARY KEY, matter TEXT NOT NULL REFERENCES matter, turn TEXT NOT NULL REFERENCES turn,
  revision INTEGER NOT NULL, candidate TEXT NOT NULL, reader TEXT NOT NULL, setting TEXT NOT NULL,
  evidence BLOB NOT NULL, at TEXT NOT NULL) STRICT;

""")

# S27: the last successful dispatch for each account; no matter content or private identity.
ROTATION_TABLE = """CREATE TABLE account_dispatch (
  account TEXT PRIMARY KEY NOT NULL, last_dispatch INTEGER NOT NULL CHECK (last_dispatch > 0)) STRICT"""
ROTATION_SHAPE = Shape("matters", 7, PRIOR_SHAPE.tables + ROTATION_TABLE + ";\n")

# S18: preparation is reversible; only a confirmed freeze sets matter.state
# to deleted. The intent survives live removal so a lost reply returns status.
DELETION_TABLES = (
    """CREATE TABLE deletion_intent (
       operation TEXT PRIMARY KEY NOT NULL, account TEXT NOT NULL, matter TEXT NOT NULL,
       browser TEXT NOT NULL, revision INTEGER NOT NULL, generation INTEGER NOT NULL,
       challenge TEXT NOT NULL, expires TEXT NOT NULL,
       phase TEXT NOT NULL CHECK (phase IN ('prepared','cancelled','frozen','accepted')),
       frozen_at TEXT, deadline TEXT, protected_sequence INTEGER, request_marks TEXT NOT NULL DEFAULT '[]') STRICT""",
    """CREATE UNIQUE INDEX one_deletion_intent ON deletion_intent(matter)
       WHERE phase IN ('prepared','frozen','accepted')""",
    """CREATE TABLE request_scope (
       account TEXT NOT NULL, number TEXT NOT NULL, matter TEXT NOT NULL,
       PRIMARY KEY (account, number), FOREIGN KEY (account, number) REFERENCES request(account, number)) STRICT""",
    "CREATE INDEX request_scope_matter ON request_scope(matter)",
    """CREATE TABLE denied_request (
       fingerprint TEXT PRIMARY KEY NOT NULL, deadline TEXT NOT NULL) STRICT""",
    """CREATE TABLE account_denial (
       account TEXT PRIMARY KEY NOT NULL, operation TEXT UNIQUE NOT NULL, generation INTEGER NOT NULL,
       frozen_at TEXT NOT NULL, deadline TEXT NOT NULL, protection TEXT NOT NULL,
       phase TEXT NOT NULL CHECK (phase IN ('frozen','accepted')), protected_sequence INTEGER) STRICT""",
)
DELETION_SHAPE = Shape("matters", 8, ROTATION_SHAPE.tables + ";\n".join(DELETION_TABLES) + ";\n")

PRESENTATION_TABLES = ("""CREATE TABLE private_delivery (
  id TEXT PRIMARY KEY, account TEXT NOT NULL, matter TEXT, browser TEXT, view TEXT, guard TEXT NOT NULL,
  digest TEXT NOT NULL, rendition BLOB NOT NULL, caution TEXT NOT NULL, at TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('possible','consumed','confirmed','unsent'))) STRICT""",
    "CREATE INDEX delivery_scope ON private_delivery(account,matter)")
PRESENTATION_SHAPE = Shape("matters", 9, DELETION_SHAPE.tables + ";\n".join(PRESENTATION_TABLES) + ";\n")

FOLDER_TABLES = (
    """CREATE TABLE folder_item (
       item TEXT PRIMARY KEY NOT NULL, account TEXT NOT NULL, revision INTEGER NOT NULL,
       state TEXT NOT NULL CHECK(state IN ('active','removed')),
       name BLOB, source BLOB, projection BLOB, approval TEXT,
       purpose TEXT, request TEXT NOT NULL, UNIQUE(account,request)) STRICT""",
    "CREATE INDEX folder_owner ON folder_item(account,state)",
)
FOLDER_SHAPE = Shape("matters", 10, PRESENTATION_SHAPE.tables + ";\n".join(FOLDER_TABLES) + ";\n")
RENDITION_TABLES = (
    """CREATE TABLE rendition (
       id TEXT PRIMARY KEY NOT NULL, account TEXT NOT NULL, matter TEXT NOT NULL, entry TEXT NOT NULL,
       projection TEXT NOT NULL, format TEXT NOT NULL CHECK(format IN ('word','pdf')),
       caution TEXT NOT NULL, digest TEXT NOT NULL, inspection TEXT NOT NULL, renderer TEXT NOT NULL,
       data BLOB NOT NULL, made TEXT NOT NULL) STRICT""",
    "CREATE INDEX rendition_scope ON rendition(account,matter)",
)
RENDITION_SHAPE = Shape("matters", 11, FOLDER_SHAPE.tables + ";\n".join(RENDITION_TABLES) + ";\n")
STANDING_TABLES = (
    "ALTER TABLE turn ADD COLUMN purpose TEXT NOT NULL DEFAULT 'ordinary' CHECK(purpose IN ('ordinary','standing'))",
    "DROP INDEX one_open_turn",
    "CREATE UNIQUE INDEX one_open_turn ON turn(matter) WHERE state<>'done' AND purpose='ordinary'",
    """CREATE TABLE work_provenance (
       matter TEXT NOT NULL, entry INTEGER NOT NULL, edition TEXT NOT NULL,
       proof TEXT NOT NULL, contributors BLOB NOT NULL, PRIMARY KEY(matter,entry)) STRICT""",
    """CREATE TABLE standing_work (
       turn TEXT PRIMARY KEY NOT NULL, account TEXT NOT NULL, matter TEXT NOT NULL,
       key TEXT UNIQUE NOT NULL, revision INTEGER NOT NULL, prior TEXT NOT NULL, target TEXT NOT NULL,
       scope TEXT NOT NULL, source TEXT NOT NULL, proof TEXT NOT NULL, epoch INTEGER NOT NULL,
       state TEXT NOT NULL CHECK(state IN ('pending','complete','stale')), result BLOB, receipt TEXT, review TEXT,
       attempt INTEGER NOT NULL DEFAULT 1, made TEXT NOT NULL) STRICT""",
    "CREATE INDEX standing_matter ON standing_work(account,matter)",
    """CREATE TABLE work_change (
       matter TEXT NOT NULL, entry INTEGER NOT NULL, checked_by TEXT NOT NULL,
       state TEXT NOT NULL CHECK(state IN ('changed','unchanged','unexamined')),
       finding BLOB NOT NULL, PRIMARY KEY(matter,entry,checked_by)) STRICT""",
)
STANDING_SHAPE = Shape("matters", 12, RENDITION_SHAPE.tables + ";\n".join(STANDING_TABLES) + ";\n")

FEEDBACK_TABLES = (
    """CREATE TABLE feedback (
       id TEXT PRIMARY KEY NOT NULL, account TEXT NOT NULL, matter TEXT NOT NULL REFERENCES matter,
       entry INTEGER NOT NULL, revision INTEGER NOT NULL, policy TEXT NOT NULL,
       digest TEXT NOT NULL, projection BLOB NOT NULL, proof BLOB NOT NULL,
       state TEXT NOT NULL CHECK(state IN ('preview','submitted')),
       operation TEXT, created TEXT NOT NULL, UNIQUE(account,operation)) STRICT""",
    "CREATE INDEX feedback_parent ON feedback(account,matter,state)",
)
FEEDBACK_SHAPE = Shape("matters", 13, STANDING_SHAPE.tables + ";\n".join(FEEDBACK_TABLES) + ";\n")
#: The effort the advocate chose for the lead's work on a turn (the owner's word, 21 December 2026). Older turns count as medium.
EFFORT_TABLES = ("ALTER TABLE turn ADD COLUMN effort TEXT NOT NULL DEFAULT 'medium' CHECK(effort IN ('low','medium','high'))",)
EFFORT_SHAPE = Shape("matters", 14, FEEDBACK_SHAPE.tables + ";\n".join(EFFORT_TABLES) + ";\n")
#: DR-047: the advocate's acknowledgement of a draft's open faults, before it may be downloaded; and what the lead puts on the board while
#: it works, shown as not yet reviewed until its turn's reply is saved.
REVIEW_LIMIT_TABLES = (
    """CREATE TABLE objections_acknowledged (
       matter TEXT NOT NULL REFERENCES matter, number INTEGER NOT NULL, at TEXT NOT NULL,
       PRIMARY KEY (matter, number)) STRICT""",
    """CREATE TABLE board_pending (
       matter TEXT NOT NULL REFERENCES matter, turn TEXT NOT NULL REFERENCES turn, number INTEGER NOT NULL,
       item BLOB NOT NULL, at TEXT NOT NULL, PRIMARY KEY (turn, number)) STRICT""",
)
REVIEW_LIMIT_SHAPE = Shape("matters", 15, EFFORT_SHAPE.tables + ";\n".join(REVIEW_LIMIT_TABLES) + ";\n")
#: CR-12: the account that NM keeps of each issue from one message to the next. A corrected entry is a new version, and the earlier one stays.
ISSUE_ACCOUNT_TABLES = (
    """CREATE TABLE issue_account (
       matter TEXT NOT NULL REFERENCES matter, number INTEGER NOT NULL, version INTEGER NOT NULL, turn TEXT NOT NULL REFERENCES turn,
       item BLOB NOT NULL, at TEXT NOT NULL, stamp TEXT NOT NULL, PRIMARY KEY (matter, number, version)) STRICT""",
)
ISSUE_ACCOUNT_SHAPE = Shape("matters", 16, REVIEW_LIMIT_SHAPE.tables + ";\n".join(ISSUE_ACCOUNT_TABLES) + ";\n")
#: CR-13 to CR-17 and CR-19: what was shown before its independent reading, with that reading when it comes; where each question of NM's stands;
#: what is kept beside an entry that never changes; and how NM's own checks did, in numbers alone, which belong to no matter and to no account.
SHOWN_FIRST_TABLES = (
    """CREATE TABLE later_reading (
       matter TEXT NOT NULL REFERENCES matter, entry INTEGER NOT NULL, turn TEXT NOT NULL REFERENCES turn, round INTEGER NOT NULL,
       revision INTEGER NOT NULL, together TEXT NOT NULL, given BLOB NOT NULL, receipt TEXT, change INTEGER NOT NULL,
       PRIMARY KEY (matter, entry)) STRICT""",
    "CREATE INDEX later_reading_of ON later_reading(turn)",
    """CREATE TABLE question_standing (
       matter TEXT NOT NULL REFERENCES matter, question INTEGER NOT NULL, entry INTEGER NOT NULL, waits INTEGER NOT NULL,
       stands BLOB NOT NULL, answer INTEGER, PRIMARY KEY (matter, question, entry)) STRICT""",
    """CREATE TABLE beside_entry (
       matter TEXT NOT NULL REFERENCES matter, entry INTEGER NOT NULL, kind TEXT NOT NULL, item BLOB NOT NULL,
       PRIMARY KEY (matter, entry, kind)) STRICT""",
    """CREATE TABLE check_figure (
       day TEXT NOT NULL, named TEXT NOT NULL, outcome TEXT NOT NULL, times INTEGER NOT NULL,
       PRIMARY KEY (day, named, outcome)) STRICT""",
)
SHOWN_FIRST_SHAPE = Shape("matters", 17, ISSUE_ACCOUNT_SHAPE.tables + ";\n".join(SHOWN_FIRST_TABLES) + ";\n")
#: CR-28: what the lead says that the files hold, paper by paper, and what the advocate put right in it, which is of no turn. A corrected entry is a
#: new version, and the earlier one stays. What a file is called is kept with the file itself.
PAPER_LIST_TABLES = (
    """CREATE TABLE paper_list (
       matter TEXT NOT NULL REFERENCES matter, number INTEGER NOT NULL, version INTEGER NOT NULL, turn TEXT REFERENCES turn,
       item BLOB NOT NULL, at TEXT NOT NULL, stamp TEXT NOT NULL, PRIMARY KEY (matter, number, version)) STRICT""",
)
SHAPE = Shape("matters", 18, SHOWN_FIRST_SHAPE.tables + ";\n".join(PAPER_LIST_TABLES) + ";\n")
