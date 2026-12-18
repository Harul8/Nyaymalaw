"""H23, labels (docs/03_design/part-05-matter-store.md, section 2.2): the matter's register of what each label stands for."""
from __future__ import annotations

import sqlite3

from nm.matter_store.cards import H23
from nm.matter_store.shared import Answer, Shared, moment_now, refused, stamp
from nm.shared import labels
from nm.shared.failures import Failure


class Labels(Shared):
    def __init__(self, database, key):
        super().__init__(database, key)
        self.give_out = self._writes(H23, "give_out", self._give_out)
        self.name_dispute = self._writes(H23, "name_dispute", self._name_dispute)
        self.resolve = self._reads(H23, "resolve", self._resolve)
        self.shown = self._writes(H23, "shown", self._shown)
        self.save_calculation = self._writes(H23, "save_calculation", self._save_calculation)
        self.calculation_current = self._reads(H23, "calculation_current", self._calculation_current)

    def _save_calculation(self, db: sqlite3.Connection, *, account: str, matter: str, turn: str,
                          hold: int, step: str, expected_revision: int, trace: str) -> Answer:
        row = self._owned_turn(db, account, turn)
        operation = db.execute("SELECT state FROM step WHERE turn=? AND name=?", (turn, step)).fetchone()
        if (row["matter"] != matter or not self._holds(row, hold) or not step.startswith(turn + "/")
                or not operation or operation["state"] != "started"
                or self._inbox_revision(db, matter) != expected_revision or not trace.strip()):
            raise Failure("handover.refused", kind="InboxChanged")
        identity = "|".join((turn, step, str(expected_revision), "calculation-v1"))
        return self._give_one(db, matter, "calculation-v1", kind="C", document=identity,
                              points_to="NM's checked arithmetic", words=trace)

    def _calculation_current(self, db: sqlite3.Connection, *, account: str, matter: str, turn: str,
                             revision: int, label: str) -> Answer:
        self._owned(db, account, matter)
        if self._owned_turn(db, account, turn)["matter"] != matter or self._inbox_revision(db, matter) != revision:
            return {"current": False}
        source = self._stands_for(db, matter, label)
        origin = (source.get("document", "") if source else "").split("|")
        if (len(origin) != 4 or origin[0] != turn or origin[2] != str(revision)
                or not origin[1].startswith(turn + "/library/")):
            return {"current": False}
        found = db.execute("SELECT 1 FROM shown JOIN step ON step.turn=shown.turn AND step.name=shown.step "
                           "WHERE shown.matter=? AND shown.turn=? AND shown.label=? AND shown.step=? AND step.state='done'",
                           (matter, turn, label, origin[1])).fetchone()
        return {"current": found is not None}

    def _give_out(self, db: sqlite3.Connection, *, account: str, matter: str, library: str, passages: list[Answer]) -> Answer:
        self._owned(db, account, matter)
        return {"given": [self._give_one(db, matter, library, **one) for one in passages]}

    def _give_one(self, db: sqlite3.Connection, matter: str, library: str, *, kind: str, document: str, points_to: str, words: str,
                  place: str | None = None) -> Answer:
        if (place is not None) != (kind in labels.WITH_A_PLACE):
            raise refused("H23 give_out", "place", "a judgment's passage has a paragraph, and a provision has none",
                           "Give the paragraph for a judgment only.")
        place = place or ""
        source = self._key.fingerprint(matter, kind, library, document, place)
        previous_source = self._key.fingerprint(matter, kind, document, place)
        row = db.execute("SELECT number, words, points_to FROM passage WHERE matter = ? AND kind = ? AND library = ? AND source IN (?, ?)",
                         (matter, kind, library, source, previous_source)).fetchone()
        if row is None:
            whole = self._key.fingerprint(matter, kind, library, document)
            previous_whole = self._key.fingerprint(matter, kind, document)
            known = db.execute("SELECT number FROM passage WHERE matter = ? AND kind = ? AND library = ? AND document IN (?, ?)",
                               (matter, kind, library, whole, previous_whole)).fetchone()
            if known:
                number = known["number"]
            elif hasattr(db, "allocate"):
                number = db.allocate(matter, kind)
            else:
                number = db.execute("SELECT coalesce(max(number), 0) + 1 FROM passage WHERE matter = ? AND kind = ?",
                                    (matter, kind)).fetchone()[0]
            tied = (matter, "passage", kind, number, place)
            db.execute("INSERT INTO passage VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (matter, kind, number, place, source, whole, self._lock(document, *tied, "held_as"),
                        self._lock(points_to, *tied, "points_to"), self._lock(words, *tied, "words"), library, moment_now(),
                        stamp(library=library)))
        else:
            number = row["number"]
            tied = (matter, "passage", kind, number, place)
            if (words != self._unlock(row["words"], *tied, "words")
                    or points_to != self._unlock(row["points_to"], *tied, "points_to")):
                raise Failure("handover.refused", kind="ConflictingEdition")
        return {"label": str(labels.Label(kind, number, place or None)), "words": words}

    def _name_dispute(self, db: sqlite3.Connection, *, account: str, matter: str, name: str) -> Answer:
        self._owned(db, account, matter)
        if not name.strip():
            raise refused("H23 name_dispute", "name", "the dispute has no name", "Say what the dispute is.")
        named = self._key.fingerprint(matter, "X", " ".join(name.split()))
        row = db.execute("SELECT number FROM dispute WHERE matter = ? AND named = ?", (matter, named)).fetchone()
        if row is not None:
            return {"label": f"X{row['number']}"}
        if hasattr(db, "allocate"):
            number = db.allocate(matter, "X")
        else:
            number = db.execute("SELECT coalesce(max(number), 0) + 1 FROM dispute WHERE matter = ?", (matter,)).fetchone()[0]
        db.execute("INSERT INTO dispute (matter, number, version, name, named, state, at, stamp) VALUES (?, ?, 1, ?, ?, 'proposed', ?, ?)",
                   (matter, number, self._lock(name, matter, "dispute", number, 1, "name"), named, moment_now(), stamp()))
        return {"label": f"X{number}"}

    def _resolve(self, db: sqlite3.Connection, *, account: str, matter: str, label: str) -> Answer:
        self._owned(db, account, matter)
        found = self._stands_for(db, matter, label)
        if found is None:
            raise refused("H23 resolve", "label", "this label was never given out in this matter", "Use a label that was given.")
        return {"label": label, **found}

    def _stands_for(self, db: sqlite3.Connection, matter: str, label: str) -> Answer | None:
        one = labels.read(label)
        return {"M": self._an_entry, "X": self._a_dispute, "D": self._paper_label}.get(one.kind, self._a_passage)(db, matter, one)

    def _an_entry(self, db: sqlite3.Connection, matter: str, one: labels.Label) -> Answer | None:
        row = db.execute("SELECT whose, words FROM entry WHERE matter = ? AND number = ?", (matter, one.number)).fetchone()
        return row and {"points_to": {"message": "the advocate's message", "reply": "NM's reply", "question": "NM's question"}[row["whose"]],
                        "words": self._unlock(row["words"], matter, "entry", one.number, "words")}

    def _a_dispute(self, db: sqlite3.Connection, matter: str, one: labels.Label) -> Answer | None:
        row = db.execute("SELECT version, name FROM dispute WHERE matter = ? AND number = ? ORDER BY version DESC",
                         (matter, one.number)).fetchone()
        return row and {"points_to": "a dispute", "words": self._unlock(row["name"], matter, "dispute", one.number, row["version"], "name")}

    def _a_passage(self, db: sqlite3.Connection, matter: str, one: labels.Label) -> Answer | None:
        tied = (matter, "passage", one.kind, one.number, one.place or "")
        row = db.execute("SELECT held_as, points_to, words, library FROM passage WHERE matter = ? AND kind = ? AND number = ? AND place = ?",
                         (matter, one.kind, one.number, one.place or "")).fetchone()
        return row and {"points_to": self._unlock(row["points_to"], *tied, "points_to"), "words": self._unlock(row["words"], *tied, "words"),
                        "library": row["library"], "document": self._unlock(row["held_as"], *tied, "held_as"), "place": one.place}

    def _shown(self, db: sqlite3.Connection, *, account: str, matter: str, turn: str, step: str, labels: list[str]) -> Answer:
        for one in labels:
            self._resolve(db, account=account, matter=matter, label=one)
        if self._owned_turn(db, account, turn)["matter"] != matter:
            raise refused("H23 shown", "turn", "this turn is of another matter", "Name the matter's own turn.")
        db.executemany("INSERT INTO shown VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING", [(matter, one, turn, step, moment_now()) for one in labels])
        return {}
