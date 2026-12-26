"""What is read of a matter: H44 for the parts that work on it, and H7 for the advocate's page (docs/03_design/part-05-matter-store.md,
section 2.2)."""
from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable

from nm.matter_store.cards import (ASKED_AT_WORK, AT_WORK, CERTAIN, CONVERSATION, H3, H7, H44, H90, IN_DOUBT, IN_REHEARSAL, PAPER_FAILURES,
                                   PAPERS_READ, SAFE_PROGRESS)
from nm.matter_store.labels import Labels
from nm.matter_store.questions import CLOSED
from nm.matter_store.shared import FIRST_ANSWER, Answer, moment_now, refused
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.shared.labels import cited_in, left_out, rewritten
from nm.shared.labels import read as label_of
from nm.shared.projection import (MAY_BE_SAID_THERE, MUST, SAID_IN_REHEARSAL, all_last_days, candidate_fingerprint, draft_matches, in_words,
                                  last_days_counted, objections_text, projection_text)
from nm.shared.outward import clear_projection, omission_note, safe_title
from nm.shared.wording import from_pages, writes

#: Said beside the file of a draft that the advocate took out with faults still open.
STILL_OPEN_BESIDE = "NM's checks left points open on this draft, and the file does not show them. Settle the points below the draft before you send it."


class Reading(Labels):
    def __init__(self, database, key):
        super().__init__(database, key)
        self.conversation = self._reads(H44, "conversation", self._conversation)
        self.draft_position = self._reads(H44, "draft_position", self._draft_position)
        self.draft_for_render = self._reads(H44, "draft_for_render", self._draft_for_render)
        self.export_source = self._reads(H44, "export_source", self._export_source)
        self.proposed_outward = self._reads(H44, "proposed_outward", self._proposed_outward)
        self.prior_title = self._reads(H44, "prior_title", self._prior_title)
        self.disputes = self._reads(H44, "disputes", self._disputes)
        self.list = self._reads(H7, "list", self._list)
        self.list_position = self._reads(H7, "list_position", self._list_position)
        self.open = self._provide(H7, "open", self._open, news=self._any_change)
        self.passage = self._reads(H7, "passage", self._passage)
        self.check_read_view = self._reads(H7, "check_read_view", self._check_read_view)
        self.status_in_view = self._provide(H7, "status_in_view", self._status_in_view, news=self._read_change)
        self.open_in_view = self._reads(H7, "open_in_view", self._open_in_view)
        self.passage_in_view = self._reads(H7, "passage_in_view", self._passage_in_view)
        self.paper_pages_in_view = self._reads(H7, "paper_pages_in_view", self._paper_pages_in_view)
        self.acknowledge_objections = self._writes(H3, "acknowledge_objections", self._acknowledge_objections)
        self.put_on_board = self._writes(H90, "put_on_board", self._put_on_board)
        self.notes_on_board = self._reads(H90, "notes_on_board", self._notes_on_board)

    def _conversation(self, db: sqlite3.Connection, *, account: str, matter: str, stood: str | None = None, without: str | None = None) -> Answer:
        self._owned(db, account, matter)
        belongs = self._stood(db, account, matter, stood, without)
        resolved = [{"question": f"M{one['question']}", "answer": f"M{one['answer']}"}
                    for one in db.execute("SELECT question,answer,reply FROM checked_answer WHERE matter=? ORDER BY question", (matter,)) if belongs(one["reply"])]
        questions = [{"question": f"M{question}", "stands": one["stands"], "said_in": f"M{one['answer'] or one['when']}"}
                     for question, one in sorted(self._stand(db, matter, belongs).items()) if one["stands"] != IN_REHEARSAL]
        situation = self._situation(db, matter, self._overtaken(db, matter), belongs)
        parts, rehearsed, lines = self._parts_taken(db, matter), self._rehearsed(db, matter), self._lines_beside(db, matter)
        return {"entries": [{
            "label": f"M{row['number']}", "whose": row["whose"], "at": clock.read(row["at"]),
            "words": self._unlock(row["words"], matter, "entry", row["number"], "words"),
            "answers": f"M{row['answers']}" if row["answers"] else None,
            **({"draft": True} if row["form"] == "draft" and row["structured"] else {}),
            **({"conversation": True} if row["form"] == CONVERSATION else {}),
            **({"at_work": True} if row["form"] in AT_WORK else {}),
            **({"rehearsal": parts[row["number"]]} if row["number"] in parts else {}),
            **({"rehearsed": rehearsed[row["number"]]} if row["number"] in rehearsed else {}),
            **({"lines": lines[row["number"]]} if row["number"] in lines else {}),
            **({"open": left} if row["whose"] != "message" and (left := self._left_open(self._reading_of(db, matter, row["number"]))) else {}),
        } for row in db.execute("SELECT e.*,r.form,r.projection IS NOT NULL AS structured FROM entry e LEFT JOIN reply r "
                                "ON e.matter=r.matter AND e.number=r.number WHERE e.matter=? ORDER BY e.number", (matter,)) if belongs(row["number"])],
                **({"resolved": resolved} if resolved else {}), **({"questions": questions} if questions else {}),
                **({"situation": situation} if situation else {})}

    def _draft_record(self, db, matter, number):
        row = db.execute("SELECT e.words,e.turn,r.projection FROM entry e JOIN reply r ON r.matter=e.matter AND r.number=e.number "
                         "WHERE e.matter=? AND e.number=? AND r.form='draft'", (matter, number)).fetchone()
        if not row or not row["projection"]:
            raise Failure("handover.refused", kind="DraftMissing")
        projection = json.loads(self._unlock(row["projection"], matter, "reply", number, "projection"))
        draft = projection.get("draft")
        words = self._unlock(row["words"], matter, "entry", number, "words")
        revision = self._made_with(db, matter, number)
        if not draft or not revision or not draft_matches(draft, words):
            raise Failure("handover.refused", kind="DraftMissing")
        key = candidate_fingerprint(self._key, matter, row["turn"], revision, "draft", words, projection)
        proof = db.execute("SELECT receipt,reader,setting,evidence FROM review_assessment WHERE matter=? AND turn=? AND revision=? AND candidate=? "
                           "ORDER BY at DESC LIMIT 1",
                           (matter, row["turn"], revision, key)).fetchone()
        if not proof:
            raise Failure("handover.refused", kind="ReviewMissing")
        evidence = self._unlock(proof["evidence"], matter, row["turn"], proof["receipt"])
        if self._key.fingerprint("review", key, proof["reader"], proof["setting"], evidence) != proof["receipt"]:
            raise Failure("handover.refused", kind="ReviewMissing")
        return {"key": key, "revision": revision, "audience": draft["audience"], "document": draft["document"]}, draft, projection, words, proof["receipt"]

    def _draft_position(self, db, *, account, matter, entry):
        self._owned(db, account, matter)
        position, _, _, _, _ = self._draft_record(db, matter, label_of(entry).number)
        return position

    def _draft_for_render(self, db, *, account, matter, entry, key, revision, audience, document):
        self._owned(db, account, matter)
        self._fault_material_guard(db,account=account,matter=matter,entry=entry)
        position, draft, projection, words, _ = self._draft_record(db, matter, label_of(entry).number)
        if (self._missing_revision(db, matter) or position != dict(key=key, revision=revision, audience=audience, document=document)
                or self._later_input(db, matter)(label_of(entry).number)):
            raise Failure("handover.refused", kind="DraftStale")
        styles = self._validate_folder_use(db, account, words, projection, current_snapshot=False)
        protection = projection.get("protection") or []
        if not clear_projection(protection, projection.get("title"), draft["document"], draft["audience"], draft["instrument"]):
            raise Failure("handover.refused", kind="ProtectionChanged")
        note = omission_note(draft)
        return {"instrument": draft["instrument"], **({"styles": styles} if styles else {}),
                **({"protection": protection} if protection else {}), **({"omission_notice": note} if note else {})}

    def _export_source(self, db, *, account, matter, entry):
        self._owned(db, account, matter)
        if entry.startswith("turn-"):
            return self._standing_export_source(db,account=account,matter=matter,entry=entry)
        fault_proof=self._fault_material_guard(db,account=account,matter=matter,entry=entry).get("proof")
        number = label_of(entry).number
        self._protect_standing_export(db,matter,entry)
        row = db.execute("SELECT e.*,r.form,r.projection FROM entry e JOIN reply r ON r.matter=e.matter AND r.number=e.number "
                         "WHERE e.matter=? AND e.number=? AND e.whose='reply'", (matter, number)).fetchone()
        if row is None or self._missing_revision(db, matter):
            raise Failure("handover.refused", kind="ExportChanged")
        if row["form"] == "draft":
            if self._faults_unacknowledged(db, matter, number):
                raise Failure("handover.refused", kind="ObjectionsOpen")
            position, _, _, _, proof = self._draft_record(db, matter, number)
            source = self._draft_for_render(db, account=account, matter=matter, entry=entry, **position)
            styles = source.get("styles", [])
            key = self._key.fingerprint("export draft", position["key"], json.dumps(styles, sort_keys=True, ensure_ascii=False))
            if fault_proof:
                key=self._key.fingerprint("fault reissue",key,fault_proof)
                proof=self._key.fingerprint("current checked reissue",proof,fault_proof)
            # Its open points can quote the private notes, so they never go into the file, which is meant for others. The advocate is told beside it.
            if self._left_open(self._reading_of(db, matter, number)):
                source["omission_notice"] = " ".join(filter(None, (source.get("omission_notice"), STILL_OPEN_BESIDE)))
            template = self._folder_template(db, account, styles)
            return {"key": key, "text": source["instrument"], "draft": True, **({"template": template} if template else {}),
                    "review": proof, **({field: source[field] for field in ("styles", "protection", "omission_notice") if source.get(field)})}
        projection = json.loads(self._unlock(row["projection"], matter, "reply", number, "projection")) if row["projection"] else None
        original = self._unlock(row["words"], matter, "entry", number, "words")
        revision = self._made_with(db, matter, number)
        candidate = candidate_fingerprint(self._key, matter, row["turn"], revision, row["form"], original, projection)
        proof = db.execute("SELECT receipt,reader,setting,evidence FROM review_assessment WHERE matter=? AND turn=? AND revision=? AND candidate=? "
                           "ORDER BY at DESC LIMIT 1", (matter,row["turn"],revision,candidate)).fetchone()
        if not proof or self._key.fingerprint("review", candidate, proof["reader"], proof["setting"],
                                             self._unlock(proof["evidence"], matter, row["turn"], proof["receipt"])) != proof["receipt"]:
            raise Failure("handover.refused", kind="ReviewMissing")
        outward = (projection or {}).get("outward")
        if not outward or outward["mode"] == "held" or self._later_input(db, matter)(number):
            raise Failure("handover.refused", kind="ExportChanged")
        words = original if outward["mode"] == "same" else outward["words"]
        text = self._outward_text(db, matter, words, outward.get("source_names"))
        protection = projection.get("protection") or []
        if text != outward["rendered"] or not clear_projection(protection, projection.get("title"), text):
            raise Failure("handover.refused", kind="ProtectionChanged")
        # DR-047: a reply shown after its last reading downloads with its open objections in it, protected as the reply is. One that code's
        # checks are certain of a fault in has no copy to leave the advocate's hands (CR-06).
        review = json.loads(self._unlock(proof["evidence"], matter, row["turn"], proof["receipt"]))
        if review.get("checks"):
            raise Failure("handover.refused", kind="ObjectionsOpen")
        if review.get("released"):
            text = "\n\n".join(filter(None, (objections_text(review.get("objections") or [], True), text)))
            if not clear_projection(protection, projection.get("title"), text):
                raise Failure("handover.refused", kind="ProtectionChanged")
        key = self._key.fingerprint("export reply", candidate, text)
        review=proof["receipt"]
        if fault_proof:
            key=self._key.fingerprint("fault reissue",key,fault_proof)
            review=self._key.fingerprint("current checked reissue",review,fault_proof)
        return {"key": key, "text": text, "draft": False, "review": review,
                **({"protection": protection} if protection else {})}

    def _proposed_outward(self, db, *, account, matter, words, source_names=None):
        self._owned(db, account, matter)
        return {"text": self._outward_text(db, matter, words, source_names)}

    def _outward_text(self, db, matter, words, source_names):
        cites = self._called(self._cited(db, matter, words))
        names = {one["source"]: one["name"] for one in source_names or []}
        places = {cite["label"]: str(index) for index, cite in enumerate(cites, 1)}
        if len(names) != len(source_names or []) or not set(names) <= places.keys():
            raise Failure("handover.refused", kind="ProjectionInvalid")
        if any("[withheld: protected identity]" not in name for name in names.values()):
            raise Failure("handover.refused", kind="ProjectionInvalid")
        text = rewritten(words, lambda label: f"[{places[label]}]" if label in places else "", " ")
        if cites:
            text += "\n\nSources\n" + "\n".join(f"[{index}] {names.get(cite['label'], cite['called'])}" for index, cite in enumerate(cites, 1))
        return text

    def _disputes(self, db: sqlite3.Connection, *, account: str, matter: str, stood: str | None = None) -> Answer:
        self._owned(db, account, matter)
        belongs = self._stood(db, account, matter, stood)
        rows = {row["number"]: row for row in db.execute("SELECT * FROM dispute WHERE matter = ? ORDER BY number, version", (matter,))
                if not row["reply"] or belongs(row["reply"])}.values()
        return {"disputes": [{
            "label": f"X{row['number']}", "state": row["state"], "reply": f"M{row['reply']}" if row["reply"] else None,
            "name": self._unlock(row["name"], matter, "dispute", row["number"], row["version"], "name"),
            "standing": self._unlock(row["standing"], matter, "dispute", row["number"], row["version"], "standing")
            if row["standing"] else None,
            **({"priority": row["priority"]} if row["priority"] is not None else {}),
        } for row in rows]}

    # ---------------------------------------------------------------------------------------------- H7, matters and the board ---

    def _list(self, db: sqlite3.Connection, *, account: str, with_position: bool = False) -> Answer:
        rows = db.execute(
            "SELECT matter.*, turn.state AS doing, "
            " EXISTS (SELECT 1 FROM entry AS reply WHERE reply.matter = matter.id AND reply.whose = 'reply' AND reply.change > matter.seen) AS new, "
            " EXISTS (SELECT 1 FROM entry AS asked WHERE asked.matter = matter.id AND asked.whose = 'question' AND coalesce("
            "  (SELECT now.waits FROM question_standing AS now WHERE now.matter = matter.id AND now.question = asked.number "
            "   ORDER BY now.entry DESC LIMIT 1), CASE WHEN EXISTS "
            "  (SELECT 1 FROM entry AS given WHERE given.matter = matter.id AND given.answers = asked.number) OR EXISTS "
            "  (SELECT 1 FROM checked_answer AS given WHERE given.matter = matter.id AND given.question = asked.number) THEN 0 ELSE 1 END) = 1) AS asked "
            "FROM matter LEFT JOIN turn ON turn.matter = matter.id AND turn.state <> 'done' AND turn.purpose='ordinary' "
            "WHERE matter.account = ? AND matter.state <> 'deleted' "
            "AND NOT EXISTS (SELECT 1 FROM deletion_intent d WHERE d.matter=matter.id AND d.phase='prepared' AND d.expires>?) "
            "ORDER BY matter.last_message DESC, matter.rowid DESC", (account, moment_now())).fetchall()
        return {"matters": [{
            "matter": row["id"], "name": self._name(db, row), "state": row["state"], "last_message": clock.read(row["last_message"]),
            "doing": row["doing"] or "nothing", "new_reply": bool(row["new"]), "question_waiting": bool(row["asked"]),
        } for row in rows], **({"position": self._list_mark(account, rows)} if with_position else {})}

    def _list_mark(self, account, rows):
        # Bind just the authorised membership and naming/order position.
        # Transient progress and queue changes cannot invalidate it.
        scope = sorted((row["id"], row["state"], row["last_message"], self._key.fingerprint(bytes(row["title"]).hex()) if row["title"] else None)
                       for row in rows)
        return self._key.fingerprint("matter list scope", account, json.dumps(scope))

    def _list_position(self, db, *, account):
        rows = db.execute("SELECT id,state,last_message,title FROM matter WHERE account=? AND state<>'deleted' "
                          "AND NOT EXISTS (SELECT 1 FROM deletion_intent d WHERE d.matter=matter.id AND d.phase='prepared' AND d.expires>?)",
                          (account, moment_now())).fetchall()
        return {"position": self._list_mark(account, rows)}

    def _name(self, db: sqlite3.Connection, matter: sqlite3.Row) -> str:
        title = self._title_record(db, matter)
        if title and not self._missing_revision(db, matter["id"]) and title["revision"] == self._matter_revision(db, matter["id"]):
            return title["name"]
        # A user's initial words and a legacy title may contain protected people;
        # only the ordinary independent reader can approve their presentation.
        return f"Matter {matter['id'][-6:]} · {clock.read(matter['began']):%d %b %Y}"

    def _title_record(self, db, matter):
        if not matter["title"]:
            return None
        plain = self._unlock(matter["title"], matter["id"], "title")
        if not plain.startswith('{"name": '):
            return None
        try:
            title = json.loads(plain)
            if not isinstance(title, dict) or set(title) != {"name", "revision", "entry", "review", "proof"} or not safe_title(title["name"]):
                return None
            expected = self._key.fingerprint("checked title", matter["id"], title["name"], str(title["revision"]), str(title["entry"]), title["review"])
            if expected != title["proof"]:
                return None
            owned = db.execute("SELECT e.words,e.turn,r.form,r.projection,p.candidate,p.reader,p.setting,p.evidence FROM entry e "
                               "JOIN reply r ON r.matter=e.matter AND r.number=e.number JOIN review_assessment p ON p.matter=e.matter AND p.turn=e.turn "
                               "WHERE e.matter=? AND e.number=? AND p.receipt=? AND p.revision=?",
                               (matter["id"],title["entry"],title["review"],title["revision"])).fetchone()
            if not owned or not owned["projection"]:
                return None
            projection = json.loads(self._unlock(owned["projection"], matter["id"], "reply", title["entry"], "projection"))
            words = self._unlock(owned["words"], matter["id"], "entry", title["entry"], "words")
            candidate = candidate_fingerprint(self._key,matter["id"],owned["turn"],title["revision"],owned["form"],words,projection)
            evidence = self._unlock(owned["evidence"],matter["id"],owned["turn"],title["review"])
            if (projection.get("title") != title["name"] or candidate != owned["candidate"]
                    or self._key.fingerprint("review",candidate,owned["reader"],owned["setting"],evidence) != title["review"]):
                return None
            return title
        except (ValueError, TypeError):
            raise Failure("store.file_damaged") from None

    def _prior_title(self, db, *, account, matter):
        title = self._title_record(db, self._owned(db, account, matter))
        return {"name": title["name"] if title else None}

    @staticmethod
    def _any_change(found: Answer, *, after: int = 0, **_: object) -> bool:
        return found["last"] > after

    def _open(self, *, account: str, matter: str, after: int = 0, wait: int = 0) -> Answer:
        # Opening, following and reconnecting are observations, never an
        # acknowledgement of a reply or permission to resume work.
        return self._wait_for(lambda db: self._since(db, account, matter, after), lambda found: self._any_change(found, after=after), wait)

    def _turn_status(self, db, row, after):
        matter = row["id"]
        turn = db.execute("SELECT * FROM turn WHERE matter=? ORDER BY CASE WHEN state<>'done' AND purpose='ordinary' THEN 0 "
                          "WHEN state<>'done' AND purpose='standing' THEN 1 WHEN purpose='ordinary' THEN 2 ELSE 3 END,in_line DESC LIMIT 1",(matter,)).fetchone()
        lines = db.execute("SELECT * FROM progress WHERE matter = ? AND turn = ? AND change > ? ORDER BY change",
                           (matter, turn["id"], after)).fetchall()
        return {"last": row["changes"], "revision": self._inbox_revision(db, matter),
                "progress": [self._unlock(one["words"], matter, "progress", one["change"], "words") for one in lines],
                "turn": turn["state"], "code": turn["code"], "ahead": self._ahead(db, turn["id"]) if turn["state"] == "waiting" else 0,
                "turn_id": turn["id"], "turn_change": turn["change"]}

    @staticmethod
    def _entries_since(db, matter, after):
        """What a page that has all up to this change does not have yet: each entry that came since, and each that has been read since (CR-17)."""
        return db.execute("SELECT * FROM entry WHERE matter=? AND (change>? OR number IN (SELECT entry FROM later_reading WHERE matter=? AND change>?)) "
                          "ORDER BY number", (matter, after, matter, after)).fetchall()

    def _since(self, db, account, matter, after):
        row = self._owned(db, account, matter)
        entries = self._entries_since(db, matter, after)
        status = self._turn_status(db, row, after)
        findings = self._paused_findings(db, matter, status) if status["turn"] == "paused" else None
        return {**status, "name": self._name(db, row), "entries": self._all_shown(db, matter, entries), **({"findings": findings} if findings else {})}

    def _checked_scope(self, db, account, matter, browser, view):
        self._check_view(db, dict(account=account, matter=matter, browser=browser, view=view))
        return self._owned(db, account, matter)

    def _check_read_view(self, db, *, account, matter, browser, view):
        self._checked_scope(db, account, matter, browser, view)
        return {}

    @staticmethod
    def _safe_line(line):
        if line in SAFE_PROGRESS or re.fullmatch(PAPERS_READ, line):
            return line
        for known in ("Searching the law", "Reading the law", "Reading the judgment", "Reading what later courts said"):
            if line.startswith(known + ":"):
                return known
        return "NM is at work"

    def _scoped_status(self, db, row, after):
        reset = after > row["changes"]
        status = self._turn_status(db, row, 0 if reset else after)
        change=db.execute("SELECT max(change) FROM turn WHERE matter=? AND purpose='standing'",(row["id"],)).fetchone()[0]
        reading = {} if status["turn"] == "done" or not self._later_of(db, status["turn_id"]) else {"reading_later": True}
        steps = sum(db.execute(f"SELECT count(*) FROM {table} WHERE matter=?", (row["id"],)).fetchone()[0] for table in ("board_pending", "paper_list"))
        unreviewed = self._not_yet_read(db, row["id"])
        return {**status, **reading, **({"standing_change":change} if change else {}), **({"board_steps": steps} if steps else {}),
                **({"unreviewed": unreviewed} if unreviewed else {}),
                **({"legal": True} if self._legal_work(db, row["id"]) else {}), "progress": [self._safe_line(line) for line in status["progress"]],
                "entry_last": db.execute("SELECT coalesce(max(number),0) FROM entry WHERE matter=?", (row["id"],)).fetchone()[0],
                "reset": reset}

    @staticmethod
    def _read_change(found, *, after=0, **_):
        return found["last"] != after

    def _status_in_view(self, *, account, matter, browser, view, after=0, wait=0):
        def look(db):
            row = self._checked_scope(db, account, matter, browser, view)
            return self._scoped_status(db, row, after)
        return self._wait_for(look, lambda found: self._read_change(found, after=after), wait)

    #: Each reply of NM's in work that is done, with the reply that ended that work: in its own turn, or in the turn of the answer that it
    #: had stopped for.
    _ENDED_WITH = """WITH RECURSIVE work(ended, unit) AS (
                       SELECT e.number, e.turn FROM entry e JOIN turn t ON t.id=e.turn AND t.state='done'
                       WHERE e.matter=? AND e.whose='reply' AND NOT EXISTS (
                        SELECT 1 FROM entry later JOIN reply l ON l.matter=later.matter AND l.number=later.number AND l.form<>?
                        WHERE later.matter=e.matter AND later.turn=e.turn AND later.number>e.number)
                       UNION SELECT w.ended, q.turn FROM work w JOIN entry a ON a.turn=w.unit AND a.whose='message' AND """ + FIRST_ANSWER + """
                       JOIN entry q ON q.matter=a.matter AND q.number=a.answers AND q.whose='question'
                       JOIN reply f ON f.matter=q.matter AND f.number=q.number AND f.form='question')
                     SELECT e.number, max(w.ended) AS ended FROM work w JOIN entry e ON e.turn=w.unit AND e.whose='reply' GROUP BY e.number"""

    def _later_input(self, db, matter) -> Callable[[int], bool]:
        """Whether the advocate has written something since a reply of NM's that NM has not worked with. A part of the work (CR-09) goes with
        the reply that ended that work: the whole was read once more with it, and it says what in the part no longer stands. What a later reading
        (CR-17) had NM say goes with the last message that this reading knew."""
        revision, ended = self._matter_revision(db, matter), {one["number"]: one["ended"] for one in db.execute(self._ENDED_WITH, (matter, ASKED_AT_WORK))}
        ended |= {one["entry"]: one["revision"] for one in db.execute("SELECT entry,revision FROM later_reading WHERE matter=? AND round>1", (matter,))}
        return lambda number: ended.get(number, number) < revision

    def _overtaken(self, db, matter) -> Callable[[int], bool]:
        """The same, or that input is missing after a recovery: a reply that the board no longer shows as how things stand."""
        missing, later = self._earlier_work(db, matter), self._later_input(db, matter)
        return lambda number: missing or later(number)

    def _situation(self, db, matter, overtaken, belongs=lambda number: True):
        for one in db.execute("SELECT number,projection FROM reply WHERE matter=? AND projection IS NOT NULL ORDER BY number DESC",
                              (matter,)):
            if not belongs(one["number"]):
                continue
            projection = json.loads(self._unlock(one["projection"], matter, "reply", one["number"], "projection"))
            fields = {name: projection[name] for name in ("stage", "urgent", "next", "missing")
                      if projection.get(name) is not None}
            if fields:
                return {"reply": one["number"], "earlier": overtaken(one["number"]), **fields}
        return None

    def _days_that_hold(self, db, matter, issues):
        """DR-018: the last days that still hold, in the lists in which they were given, each with its reply and its issue. Each dispute's come from the
        reply that last updated it; those of the whole matter from the latest reply that named them."""
        def projection_of(number):
            found = db.execute("SELECT projection FROM reply WHERE matter=? AND number=?", (matter, number)).fetchone()
            return json.loads(self._unlock(found["projection"], matter, "reply", number, "projection")) if found and found["projection"] else {}
        for one in issues:
            if one["state"] == "removed":
                continue
            plain = " ".join(one["name"].split())
            for issue in projection_of(one["reply"]).get("issues") or []:
                if issue.get("label") == one.get("label") or " ".join((issue.get("name") or "").split()) == plain:
                    yield issue.get("last_days") or [], one["reply"], one["name"]
                    break
        for one in db.execute("SELECT number FROM reply WHERE matter=? AND projection IS NOT NULL ORDER BY number DESC", (matter,)).fetchall():
            given = projection_of(one["number"]).get("last_days")
            if given is not None:
                yield given, one["number"], None
                break

    def _last_days(self, db, matter, issues, reply_sources, overtaken):
        """The last days that still hold, nearest first. Code counts each again here: the board shows that working, and marks a day that it
        does not come to, or whose words were in nothing NM has (CR-06). Where its date and its period are written opens from what the reply rests on."""
        def written(part, reply):
            """Where the source named for these words stands among those of the reply, if it writes them."""
            return next((at for at, (label, source) in enumerate(reply_sources(reply), 1)
                         if part and label == part["source"] and writes(source, part["text"], printed=from_pages(label))), None)
        def named(given, reply, issue=None):
            left = [check.get("last_day") for check in (self._reading_of(db, matter, reply).get("checks") or [] if given else [])]
            return [{"day": one["day"], "purpose": one["purpose"], "working": count.working, "reply": reply,
                     **({"counted": count.gives.isoformat()} if count.gives else {"unconfirmed": True} if {"day": one["day"], "purpose": one["purpose"]} in left else {}),
                     **{part: place for part in ("start", "period") if (place := written(one.get(part), reply))},
                     "earlier": overtaken(reply), **({"issue": issue} if issue else {})}
                    for one, count in zip(given, last_days_counted(given), strict=True)]
        return sorted((one for given, reply, issue in self._days_that_hold(db, matter, issues) for one in named(given, reply, issue)), key=lambda one: one["day"])

    def _earlier_work(self, db, matter):
        recovery = getattr(self, "_recovery", None)
        return bool(self._missing_revision(db, matter) or recovery is not None and recovery.pending_text(matter))

    def _issues_on_board(self, db, account, matter):
        """The issues that a saved reply has put on the board, each as it stands now, with that reply."""
        issued = {one["number"] for one in db.execute("SELECT number FROM reply WHERE matter=?", (matter,))}
        return [{"label": one["label"], "name": one["name"], "standing": one["standing"], "reply": reply, "state": one["state"],
                 **({"priority": one["priority"]} if "priority" in one else {})} for one in self._disputes(db, account=account, matter=matter)["disputes"]
                if one["state"] != "proposed" and one["reply"] and (reply := label_of(one["reply"]).number) in issued]

    def _board(self, db, account, row):
        matter = row["id"]
        missing = self._missing_revision(db, matter)
        overtaken = self._overtaken(db, matter)
        # What the matter began with: its first message about it, where some talk came before (CR-02).
        first = db.execute("SELECT number,words FROM entry WHERE matter=? AND whose='message' ORDER BY turn IN (SELECT e.turn FROM entry e "
                           "JOIN reply r ON r.matter=e.matter AND r.number=e.number WHERE e.matter=? AND r.form=?),number LIMIT 1",
                           (matter, matter, CONVERSATION)).fetchone()
        intent = {"number": first["number"], "words": self._unlock(first["words"], matter, "entry", first["number"], "words")}
        stand = self._stand(db, matter)
        questions = [{"number": one["number"], "words": self._question_alone(one["form"], self._unlock(one["words"], matter, "entry", one["number"], "words")),
                      **{name: said for name, said in stand.get(one["number"], {}).items() if name in ("stands", "answer")}}
                     for one in db.execute("SELECT q.number,q.words,r.form FROM entry q LEFT JOIN reply r ON r.matter=q.matter AND r.number=q.number "
                                           "WHERE q.matter=? AND q.whose='question' ORDER BY q.number", (matter,))
                     if stand.get(one["number"], {}).get("stands") not in CLOSED]
        work = [{"number": one["number"], "form": one["form"], "earlier": overtaken(one["number"])}
                 for one in db.execute("SELECT number,form FROM reply WHERE matter=? AND form NOT IN ('question',?,?,?) ORDER BY number DESC",
                                       (matter, CONVERSATION, *AT_WORK))]
        issues = [one | {"earlier": overtaken(one["reply"])} for one in self._issues_on_board(db, account, matter)]
        issues.sort(key=lambda one: (one["state"] == "removed", one.get("priority", float("inf"))))
        situation = self._situation(db, matter, overtaken)
        # Each board item's sources are among those of the reply behind it, and are named and opened from that one list.
        rests_on = {}
        def reply_sources(number):
            if number not in rests_on:
                rests_on[number] = self._rests_on(db, matter, number)
            return rests_on[number]
        for one in issues:
            one["cites"] = self._called(reply_sources(one["reply"]))
        for one in questions:
            one["cites"] = self._called(self._cited(db, matter, one["words"]))
        if situation:
            situation["cites"] = self._called(reply_sources(situation["reply"]))
        last_days = self._last_days(db, matter, issues, reply_sources, overtaken)
        for one in issues:
            del one["label"]
        held, found = False, {"gaps": []}
        try:
            found = self._paper_originals(db, account=account, matter=matter)
        except Failure as error:
            if error.code not in PAPER_FAILURES:
                raise
            held = True
        steps = self._board_in_steps(db, matter)
        return {"state": row["state"], "intent": intent, "questions": questions, "issues": issues,
                "work": work, "gaps": found["gaps"], "papers_held": held, "last_days": last_days,
                **({"papers": found["listed"]} if "listed" in found else {}), **({"in_steps": steps} if steps else {}),
                **({"situation": situation} if situation else {}),
                **({"missing_revision": missing["revision"]} if missing else {})}

    def _open_in_view(self, db, *, account, matter, browser, view, after=0):
        row = self._checked_scope(db, account, matter, browser, view)
        status = self._scoped_status(db, row, after)
        entries = self._entries_since(db, matter, 0 if status["reset"] else after)
        findings = self._paused_findings(db, matter, status) if status["turn"] == "paused" else None
        return {**status, "name": self._name(db, row), "entries": self._all_shown(db, matter, entries),
                "board": self._board(db, account, row), **({"findings": findings} if findings else {})}

    def _paused_findings(self, db, matter, status):
        """What the independent reading found when its corrections ran out, while that work is paused, so the advocate is not left
        with a bare pause. Only the findings of the lead's latest round count: later work has moved past earlier ones."""
        turn = status["turn_id"]
        rounds = [int(name.rsplit("/", 1)[1]) for (name,) in db.execute(
            "SELECT name FROM step WHERE turn=? AND name LIKE ? AND state='done'", (turn, turn + "/lead/%"))]
        if not rounds:
            return None
        name = identifiers.step_name(turn, "review-findings", max(rounds))
        found = db.execute("SELECT produced FROM step WHERE turn=? AND name=? AND state='done'", (turn, name)).fetchone()
        return self._unlock(found["produced"], matter, "step", name, "produced") if found and found["produced"] else None

    def _passage_in_view(self, db, *, account, matter, browser, view, entry, source):
        self._checked_scope(db, account, matter, browser, view)
        return self._passage(db, account=account, matter=matter, entry=entry, source=source, include_original=True)

    def _paper_pages_in_view(self, db, *, account, matter, browser, view):
        self._checked_scope(db, account, matter, browser, view)
        return self._paper_pages(db, account=account, matter=matter)

    def _all_shown(self, db: sqlite3.Connection, matter: str, entries: list[sqlite3.Row]) -> list[Answer]:
        """These entries as the page shows them, each with what it has to do with a rehearsal (CR-16)."""
        parts, rehearsed = self._parts_taken(db, matter), self._rehearsed(db, matter)
        return [self._as_shown(db, matter, one) | ({"rehearsal": parts[one["number"]]} if one["number"] in parts else {}) | (
            {"rehearsed": rehearsed[one["number"]]} if one["number"] in rehearsed else {}) for one in entries]

    def _as_shown(self, db: sqlite3.Connection, matter: str, one: sqlite3.Row) -> Answer:
        words = self._unlock(one["words"], matter, "entry", one["number"], "words")
        # A question of NM's is read independently as a reply is, and shows what was found in it as a reply does (CR-06).
        row = db.execute("SELECT form,projection FROM reply WHERE matter=? AND number=?",
                         (matter, one["number"])).fetchone() if one["whose"] != "message" else None
        projection = (json.loads(self._unlock(row["projection"], matter, "reply", one["number"], "projection"))
                      if row and row["projection"] else {})
        draft, outward = projection.get("draft"), projection.get("outward")
        fault_held=one["whose"]=="reply" and self._fault_standing(db,matter,f"M{one['number']}")[0]
        # What the advocate types is theirs, even where it looks like a label.
        cites = self._called(self._cited(db, matter, words)) if one["whose"] != "message" else []
        review = (self._review_evidence(db, matter, one["number"], one["turn"], row["form"], words, projection) if row else None) or {}
        points, checks = review.get("objections") or [], review.get("checks")
        # CR-17: nothing is taken out of NM before its independent reading. What such a reading raises was never held back for it.
        later = db.execute("SELECT receipt FROM later_reading WHERE matter=? AND entry=?", (matter, one["number"])).fetchone()
        unread = later is not None and later["receipt"] is None
        objections = {"points": points, **({"open": True} if review.get("released") and later is None else {}), **({"checks": checks} if checks else {}),
                      **({"acknowledged": True} if self._acknowledged(db, matter, one["number"]) else {})} if points or checks else None
        return {"label": f"M{one['number']}", "whose": one["whose"], "at": clock.read(one["at"]), "words": words,
                **({"objections": objections} if objections else {}),
                "answers": f"M{one['answers']}" if one["answers"] else None,
                "cites": cites, **self._counted_beside(db, matter, one["number"]),
                **({"draft": {"previous": draft.get("previous"), **({"incomplete": True} if draft.get("omissions") else {})}} if draft else {}),
                **({"export_state": "ready" if outward["mode"] == "same" else outward["mode"]} if outward and not unread else {}),
                **({"fault_held":True} if fault_held else {})}

    def _review_evidence(self, db, matter, number, turn, form, words, projection):
        """The independent reading recorded for a saved reply: what it found, and any objections it was shown with (DR-047)."""
        revision = self._made_with(db, matter, number)
        if not revision:
            return None
        candidate = candidate_fingerprint(self._key, matter, turn, revision, form, words, projection or None)
        proof = db.execute("SELECT receipt,reader,setting,evidence FROM review_assessment WHERE matter=? AND turn=? AND revision=? AND candidate=? "
                           "ORDER BY at DESC LIMIT 1", (matter, turn, revision, candidate)).fetchone()
        if not proof:
            return None
        evidence = self._unlock(proof["evidence"], matter, turn, proof["receipt"])
        if self._key.fingerprint("review", candidate, proof["reader"], proof["setting"], evidence) != proof["receipt"]:
            return None
        return json.loads(evidence)

    @staticmethod
    def _acknowledged(db, matter, number) -> bool:
        return db.execute("SELECT 1 FROM objections_acknowledged WHERE matter=? AND number=?", (matter, number)).fetchone() is not None

    @staticmethod
    def _left_open(review) -> list[dict[str, str]]:
        """The faults that a reply was shown with: those that its last independent reading held to, and what code's own checks were certain of
        (CR-06)."""
        held = [one for one in review.get("objections") or [] if one["weight"] == MUST] if review.get("released") else []
        return [{name: one[name] for name in ("about", "wrong")} for one in (*held, *(review.get("checks") or []))]

    def _reading_of(self, db, matter, number) -> dict:
        """The independent reading recorded for a saved reply or question, by its number; nothing where there is none."""
        row = db.execute("SELECT e.words,e.turn,r.form,r.projection FROM entry e JOIN reply r ON r.matter=e.matter AND r.number=e.number "
                         "WHERE e.matter=? AND e.number=?", (matter, number)).fetchone()
        if not row:
            return {}
        projection = json.loads(self._unlock(row["projection"], matter, "reply", number, "projection")) if row["projection"] else None
        return self._review_evidence(db, matter, number, row["turn"], row["form"],
                                     self._unlock(row["words"], matter, "entry", number, "words"), projection) or {}

    def _faults_unacknowledged(self, db, matter, number) -> bool:
        """Whether a reply was shown with a fault still open, which the advocate has not yet acknowledged."""
        return bool(self._left_open(self._reading_of(db, matter, number))) and not self._acknowledged(db, matter, number)

    def _acknowledge_objections(self, db, *, account, matter, entry):
        """DR-047: the advocate has read a reply's open faults; its draft may now be downloaded and copied. The page's own request, and
        its current view of this matter, were checked before this is reached."""
        self._owned(db, account, matter)
        number = label_of(entry).number
        if not self._faults_unacknowledged(db, matter, number):
            if self._acknowledged(db, matter, number):
                return {"acknowledged": "yes"}
            raise Failure("handover.refused", kind="NoOpenObjections")
        db.execute("INSERT INTO objections_acknowledged VALUES (?,?,?)", (matter, number, moment_now()))
        return {"acknowledged": "yes"}

    def _put_on_board(self, db, *, account, turn, hold, instead_of=None, **note):
        """DR-047: one entry on the board while the lead works, checked now. CR-40: nothing goes up where the words are not in the source named
        for them, or are only in what was said in a rehearsal (CR-16), or the count comes to another day: the lead is told which, and where the
        words are, at once. What code cannot check goes up, and the independent reader is told. NM's own replies, questions and arithmetic are not
        sources for it."""
        row = self._owned_turn(db, account, turn)
        if row["state"] != "running" or row["hold"] != hold:
            raise Failure("access.not_yours", kind="NotHeld")
        if row["purpose"] != "ordinary":
            raise Failure("handover.refused", kind="StandingScope")
        matter, last_day = row["matter"], note.get("last_day")
        wrong, doubts, checks = [], [], []
        parts = [note["quote"], *(last_day[name] for name in ("start", "period") if last_day and last_day.get(name))]
        for part in parts:
            if self._written_in(db, matter, part["source"], part["text"]):
                continue
            others = self._where_written(db, account=account, matter=matter, texts=[part["text"]])
            [found], [over] = others["found"], others["runs_over"]
            rehearsed = [label for label in found if self._in_rehearsal(db, matter, label) == CERTAIN]
            elsewhere = [label for label in found if label not in rehearsed]
            check = "quotation" if part is note["quote"] else "last day"
            if part["source"] in elsewhere:
                doubts.append(f"The reading of {part['source']} is uncertain.")
            elif elsewhere and self._is_typed(db, matter, part["source"]):
                wrong.append(f"The words \u201c{part['text']}\u201d are not in {part['source']}. They are in {', '.join(elsewhere[:3])}. Name the source that you mean.")
                checks.append({"check": check, "about": part["text"]})
            elif rehearsed and not elsewhere and self._is_typed(db, matter, part["source"]):
                wrong.append(f"The words \u201c{part['text']}\u201d are only in {rehearsed[0]}, which {SAID_IN_REHEARSAL}. If the matter turns on "
                             f"them, ask the advocate outside the rehearsal whether it is so, in a question that names [{rehearsed[0]}].")
                checks.append({"check": "rehearsal", "about": part["text"]})
            elif over:
                doubts.append(f"The words \u201c{part['text']}\u201d do not stand together in anything that NM has. They may run over from one page to the next.")
            elif self._is_typed(db, matter, part["source"]):
                wrong.append(f"The words \u201c{part['text']}\u201d are in nothing that you have been given. Copy them from the message, the paper or the "
                             "law that writes them.")
                checks.append({"check": check, "about": part["text"]})
            else:
                doubts.append(f"The words \u201c{part['text']}\u201d are not in {part['source']} as it was read, and that reading can itself be wrong.")
        doubts += [f"{label} {MAY_BE_SAID_THERE}." for label in dict.fromkeys(part["source"] for part in parts)
                   if self._in_rehearsal(db, matter, label) == IN_DOUBT]
        if last_day:
            note["kind"] = "last day"
            [count] = last_days_counted([last_day])
            if count.gives:
                wrong.append(f"NM's own count does not give this day. It gives {in_words(count.gives)}: {count.working[:1].lower()}{count.working[1:]}. See whether the date it counts from and "
                             "the period are what those words mean. If the law counts it in another way here, explain that in your reply.")
                checks.append({"check": "count", "about": last_day["day"]})
            elif count.doubt:
                doubts.append(f"NM's own count could not check this day: {count.doubt}.")
        if wrong:
            return {"wrong": " ".join(wrong), "checks": checks}
        kept = [json.loads(self._unlock(one["item"], matter, "board", turn, one["number"]))
                for one in db.execute("SELECT number,item FROM board_pending WHERE turn=? ORDER BY number", (turn,))]
        note |= {"words": left_out(note["words"]), "doubt": " ".join(doubts) or None}
        clean = {name: value for name, value in note.items() if value is not None}
        if instead_of is None and clean in kept:
            return {"put": kept.index(clean) + 1}
        if instead_of and instead_of > len(kept):
            instead_of = None  # What it was to replace was itself never put up.
        number = instead_of or len(kept) + 1
        item = self._lock(json.dumps(clean, ensure_ascii=False), matter, "board", turn, number)
        if instead_of is None:
            db.execute("INSERT INTO board_pending VALUES (?,?,?,?,?)", (matter, turn, number, item, moment_now()))
        else:
            db.execute("UPDATE board_pending SET item=?,at=? WHERE turn=? AND number=?", (item, moment_now(), turn, number))
        self._next_change(db, matter)
        return {"put": number}

    def _notes_on_board(self, db, *, account, turn):
        matter = self._owned_turn(db, account, turn)["matter"]
        waiting = self._notes_to_read(db, matter, turn)
        return {"notes": [{"entry": number} | note for number, note, _ in self._board_notes(db, matter, turn) if number in waiting]}

    def _notes_put(self, db, matter, turn) -> dict[int, str]:
        """The turn's entries on the board by their place, each with a print of what it says now, so that one changed since is known."""
        return {one["number"]: self._key.fingerprint("board entry", turn, str(one["number"]), self._unlock(one["item"], matter, "board", turn, one["number"]))
                for one in db.execute("SELECT number,item FROM board_pending WHERE turn=? ORDER BY number", (turn,)).fetchall()}

    def _notes_to_read(self, db, matter, turn) -> dict[int, str]:
        """Those of the turn's entries that no independent reading has settled yet."""
        stands = self._notes_read(db, matter, turn)
        return {number: says for number, says in self._notes_put(db, matter, turn).items() if stands.get(number) != "settled"}

    def _notes_read(self, db, matter, turn) -> dict[int, str]:
        """How the independent readings of this turn's replies left each of its entries: settled, or unverified where the reply was shown with a
        fault still open (DR-047). An entry that no reading had before it as it now stands is not here. A reading of before CR-09, whose reply ended
        its turn, had all of them."""
        put, stands = self._notes_put(db, matter, turn), {}
        for reply in db.execute("SELECT e.number FROM entry e JOIN reply r ON r.matter=e.matter AND r.number=e.number WHERE e.matter=? AND e.turn=? "
                                "AND r.form NOT IN (?,?) ORDER BY e.number", (matter, turn, *AT_WORK)).fetchall():
            if review := self._reading_of(db, matter, reply["number"]):
                read = review.get("notes", {str(number): says for number, says in put.items()})
                left = "unverified" if self._left_open(review) else "settled"
                stands |= {number: left for number, says in put.items() if read.get(str(number)) == says}
        return stands

    def _board_notes(self, db, matter, turn):
        """A turn's entries, each with its place and its source. One whose page no longer writes its words is left out: a second look at
        the original found that the page says something else (CR-05). One that the page never wrote as it was read stays, with that doubt. One
        that says again what an earlier one says is left out."""
        given = []
        for one in db.execute("SELECT number,item FROM board_pending WHERE turn=? ORDER BY number", (turn,)).fetchall():
            note = json.loads(self._unlock(one["item"], matter, "board", turn, one["number"]))
            quote = note["quote"]
            source = self._to_open(db, matter, quote["source"])
            if note in given or (source and quote["source"].startswith("D") and not note.get("doubt") and not writes(source, quote["text"])):
                continue
            given.append(note)
            yield one["number"], note, source

    def _board_in_steps(self, db, matter):
        """What the lead put on the board, each turn's in its order: not yet reviewed until an independent reading of a reply of that turn has had
        it; settled then; unverified if that reply was shown with a fault still open (DR-047)."""
        shown = []
        for turn in db.execute("SELECT turn, min(at) AS first FROM board_pending WHERE matter=? GROUP BY turn ORDER BY first",
                               (matter,)).fetchall():
            stands = self._notes_read(db, matter, turn["turn"])
            for number, note, source in self._board_notes(db, matter, turn["turn"]):
                shown.append({"kind": note["kind"], "words": note["words"], "quote": note["quote"]["text"],
                              "source": source["points_to"] if source else note["quote"]["source"], "status": stands.get(number, "not yet reviewed"),
                              **({"day": note["last_day"]["day"]} if note.get("last_day") else {})})
        return shown

    def _days_put(self, db, matter):
        """Each last day that the lead put on the board while it worked, and what it is for."""
        for turn in db.execute("SELECT DISTINCT turn FROM board_pending WHERE matter=?", (matter,)).fetchall():
            yield from ((one["day"], one["purpose"]) for _, note, _ in self._board_notes(db, matter, turn["turn"]) if (one := note.get("last_day")))

    @staticmethod
    def _called(cited: list[tuple[str, Answer]]) -> list[dict[str, str]]:
        """These sources as they are named to a reader."""
        cites = []
        for label, found in cited:
            called = found["points_to"]
            if label.startswith("S") and found.get("instrument") and found.get("original_anchor"):
                status = "earlier supplied" if found.get("historical") else "supplied"
                called = f"{found['instrument']} ({status}, {found['original_anchor']})"
            cites.append({"label": label, "called": called})
        return cites

    def _to_open(self, db: sqlite3.Connection, matter: str, label: str) -> Answer | None:
        """What a label stands for, to be named and opened: a page whose reading is uncertain too, which the advocate can look at for themselves."""
        one = label_of(label)
        return self._paper_label(db, matter, one, to_open=True) if one.kind == "D" else self._stands_for(db, matter, label)

    def _cited(self, db: sqlite3.Connection, matter: str, words: str, beside: tuple[str, ...] = ()) -> list[tuple[str, Answer]]:
        """The sources that NM's words cite, each once, in the order it first cites them, and then those `beside`. One that stands for nothing is
        left out: the note below the reply says so (H24)."""
        given = dict.fromkeys((*(label for citing in cited_in(words) for label in citing.labels), *beside))
        return [(label, found) for label in given if (found := self._to_open(db, matter, label))]

    def _rests_on(self, db: sqlite3.Connection, matter: str, number: int) -> list[tuple[str, Answer]]:
        """What a saved reply or question rests on: the sources of its own words first, by the places that its reader is given, and then those of
        what it put on the board."""
        entry = db.execute("SELECT e.whose,e.words,r.projection FROM entry e LEFT JOIN reply r ON r.matter=e.matter AND r.number=e.number "
                           "WHERE e.matter=? AND e.number=?", (matter, number)).fetchone()
        if not entry or entry["whose"] == "message":
            return []
        projection = json.loads(self._unlock(entry["projection"], matter, "reply", number, "projection")) if entry["projection"] else {}
        return self._cited(db, matter, self._unlock(entry["words"], matter, "entry", number, "words") + "\n\n" + projection_text(projection),
                           tuple(one[part]["source"] for one in all_last_days(projection) for part in ("start", "period") if one.get(part)))

    def _passage(self, db: sqlite3.Connection, *, account: str, matter: str, entry: str, source: int, include_original=False) -> Answer:
        self._owned(db, account, matter)
        number = label_of(entry).number
        cited = self._rests_on(db, matter, number)
        if source > len(cited):
            raise refused("H7 passage", "source", "nothing is cited there", "Use a place that opening the matter gave.")
        label, found = cited[source - 1]
        result = {"called": found["points_to"], "words": found["words"]}
        if label.startswith(("P", "J")) and found.get("library"):
            result["edition"] = found["library"]
        if include_original and label.startswith("D"):
            result["original"] = self._paper_page(db, account, matter, label_of(label))
        elif include_original and label.startswith("S"):
            try:
                result["original"] = self._paper_page(db, account, matter, label_of(found["original_anchor"]))
            except Failure as failure:
                if failure.code not in PAPER_FAILURES:
                    raise
                result["called"] += " The cleared original cannot be opened just now."
        return result
