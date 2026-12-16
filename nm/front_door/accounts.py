"""The accounts file (docs/03_design/data.md, section 5.2). Only the front door writes the accounts. Nothing uses it before S3; the rest of
its tables come with the slices that need them."""
from nm.shared.database import Shape

NAME = "accounts.db"

SHAPE = Shape("accounts", 1, """
CREATE TABLE account (
  id TEXT NOT NULL PRIMARY KEY, email BLOB NOT NULL, email_fingerprint TEXT NOT NULL UNIQUE, made TEXT NOT NULL, last_signed_in TEXT,
  stamp TEXT NOT NULL) STRICT;
CREATE TABLE session (
  secret_fingerprint TEXT NOT NULL PRIMARY KEY, account TEXT NOT NULL REFERENCES account, device TEXT, began TEXT NOT NULL,
  last_used TEXT NOT NULL, ends TEXT NOT NULL) STRICT;
CREATE INDEX session_of ON session (account);
""")
