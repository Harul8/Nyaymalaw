"""H23, labels (docs/03_design/part-05-matter-store.md, section 2.2): the matter's register of what each label stands for."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator

from nm import records
from nm.matter_store.cards import CERTAIN, H23, PAPER_FAILURES
from nm.matter_store.other_side import THEIR_MESSAGE, THEIRS_IN_REHEARSAL
from nm.matter_store.shared import Answer, Shared, moment_now, refused, stamp
from nm.paper_reader import read_by_model
from nm.shared import labels
from nm.shared.failures import Failure
from nm.shared.projection import can_name, candidate_fingerprint
from nm.shared.wording import Wording, from_pages, runs_over, wordings, writes

SUPPLIED = "supplied-v1"


class Labels(Shared):
    def __init__(self, database, key):
        super().__init__(database, key)
        self.give_out = self._writes(H23, "give_out", self._give_out)
        self.name_dispute = self._writes(H23, "name_dispute", self._name_dispute)
        self.resolve = self._reads(H23, "resolve", self._resolve)
        self.where_written = self._reads(H23, "where_written", self._where_written)
        self.not_opened = self._reads(H23, "not_opened", self._not_opened)
        self.shown = self._writes(H23, "shown", self._shown)
        self.save_calculation = self._writes(H23, "save_calculation", self._save_calculation)
        self.calculation_current = self._reads(H23, "calculation_current", self._calculation_current)
        self.admit_supplied = self._writes(H23, "admit_supplied", self._admit_supplied)
        self.supplied_current = self._reads(H23, "supplied_current", self._supplied_current)
        self.supplied_context = self._reads(H23, "supplied_context", self._supplied_context)

    @staticmethod
    def _paper_watermark(db, matter):
        return db.execute("SELECT coalesce(max(order_no),0) FROM paper_intake WHERE matter=? AND state='submitted'", (matter,)).fetchone()[0]

    @staticmethod
    def _admission_refused(problem):
        return refused("H23 admit_supplied", "ranges or basis", problem, "Identify the exact cleared instrument and its qualifying basis.")

    def _admit_supplied(self, db, *, account, matter, turn, hold, step, expected_revision, instrument, ranges, basis,
                        mark_anchor=None, mark_words=None, acknowledgement=None):
        row = self._owned_turn(db, account, turn)
        operation = db.execute("SELECT state FROM step WHERE turn=? AND name=?", (turn, step)).fetchone()
        if (row["matter"] != matter or not self._holds(row, hold) or not step.startswith(turn + "/library/")
                or not operation or operation["state"] != "started" or self._goes_by(db, row) != expected_revision):
            raise Failure("handover.refused", kind="InboxChanged")
        wanted = [labels.read(item["anchor"]) for item in ranges]
        if not wanted or len({item.number for item in wanted}) != 1:
            raise self._admission_refused("the selected ranges must identify one original document")
        paper = db.execute("SELECT id,packet FROM paper_intake WHERE matter=? AND account=? AND order_no=? AND state='submitted'",
                           (matter, account, wanted[0].number)).fetchone()
        if not paper:
            raise self._admission_refused("the selected original was never supplied to this matter")
        original = self._current_paper(paper, account, matter)
        pages = {page["anchor"]: page for page in original["pages"]}
        selected = []
        for requested, anchor in zip(ranges, wanted, strict=True):
            page = pages.get(str(anchor))
            if not page or page["status"] != "read" or page.get("audio"):
                raise self._admission_refused("the selected location is not a readable document page")
            text = page["text"]
            excerpt = requested.get("excerpt")
            exact = text if excerpt is None else excerpt
            if not exact.strip() or exact not in text or text.find(exact) != text.rfind(exact):
                raise self._admission_refused("the range is empty, inexact or ambiguous in the original")
            start = text.index(exact)
            end = start + len(exact)
            place = anchor.place if exact == text else f"{anchor.place}.{start + 1}"
            selected.append((anchor, start, end, place, exact))
        selected.sort(key=lambda item: (int(item[0].place), item[1]))
        for previous, following in zip(selected, selected[1:]):
            if previous[0] == following[0] and previous[2] > following[1]:
                raise self._admission_refused("the selected original ranges overlap")
        locations = [f"{anchor}, characters {start + 1}–{end}" for anchor, start, end, _, _ in selected]
        scope = f"{instrument} ({'; '.join(locations)})"
        evidence = {"kind": basis}
        resolution = None
        if basis == "assurance":
            if mark_anchor or mark_words:
                raise self._admission_refused("the assurance and visible bases must be recorded distinctly")
            warning = f"NM cannot independently establish the issuing source of {scope}. Reliance on this supplied copy requires your assurance."
            confirmation = f"I expressly assure NM that it may rely on this supplied copy of {instrument}."
            if acknowledgement is None:
                return {"passages": [], "warning": warning, "confirmation": confirmation}
            question, pending = self._checked_assurance(db, matter, expected_revision, acknowledgement, warning, confirmation)
            evidence.update(message=acknowledgement, question=question)
            if pending:
                resolution = {"question": question, "answer": acknowledgement}
            basis_words = f"advocate's express assurance after warning ({acknowledgement})"
        else:
            if acknowledgement or not mark_words or not mark_words.strip() or not any(
                    str(anchor) == mark_anchor and mark_words in exact for anchor, _, _, _, exact in selected):
                raise self._admission_refused("the visible basis is absent from the exact instrument ranges")
            evidence.update(anchor=mark_anchor, words=mark_words)
            basis_words = f"visible {basis} at {mark_anchor}: {mark_words}"
        metadata = {
            "instrument": instrument, "paper": paper["id"], "digest": original["clearance"]["digest"],
            "watermark": self._paper_watermark(db, matter), "basis": basis_words, "evidence": evidence,
            "locations": {place: str(anchor) for anchor, _, _, place, _ in selected},
            "ranges": locations,
        }
        document = json.dumps(metadata, ensure_ascii=False, sort_keys=True)
        results = []
        for (anchor, _, _, place, exact), location in zip(selected, locations, strict=True):
            points_to = f"{instrument}, supplied copy outside the held library at {location}. Basis: {basis_words}. Authenticity is unverified."
            given = self._give_one(db, matter, SUPPLIED, kind="S", document=document, place=place, points_to=points_to, words=exact)
            results.append({**given, "points_to": points_to, "version": "Supplied original " + original["clearance"]["digest"]})
        return {"passages": results, **({"resolution": resolution} if resolution else {})}

    def _checked_assurance(self, db, matter, revision, acknowledgement, warning, confirmation):
        number = labels.read(acknowledgement).number
        answer = db.execute("SELECT number,words,answers FROM entry WHERE matter=? AND number=? AND whose='message'", (matter, number)).fetchone()
        if not answer or not number <= revision:
            raise self._admission_refused("the acknowledgement does not answer a saved warning")
        if self._rehearsed(db, matter).get(number) == CERTAIN:
            raise self._admission_refused("the acknowledgement was said in a rehearsal, and not in answer to the warning")
        answer_words = self._unlock(answer["words"], matter, "entry", number, "words")
        if answer_words.strip() != confirmation:
            raise self._admission_refused("the advocate has not given the exact scoped assurance after the warning")
        links = self._last_answers(db, matter)
        linked = {question for question, response in links.items() if response == number}
        questions = db.execute("SELECT number,words FROM entry WHERE matter=? AND number<? AND whose='question' ORDER BY number",
                               (matter, number)).fetchall()
        matches = []
        for question in questions:
            identity = question["number"]
            if (linked and identity not in linked) or (not linked and (links.get(identity, 0) > number or not self._is_open(db, matter, identity))):
                continue
            question_words = self._unlock(question["words"], matter, "entry", identity, "words")
            if warning in question_words and confirmation in question_words:
                matches.append(identity)
        if len(matches) != 1:
            raise self._admission_refused("the express acknowledgement does not identify one matching saved warning")
        return f"M{matches[0]}", self._is_open(db, matter, matches[0])

    def _supplied_current(self, db, *, account, matter):
        self._owned(db, account, matter)
        found = []
        for row in db.execute("SELECT number,place FROM passage WHERE matter=? AND kind='S' AND qualified_review IS NOT NULL ORDER BY number,place", (matter,)):
            label = labels.Label("S", row["number"], row["place"])
            source = self._a_passage(db, matter, label)
            if source["approved"] and not source["historical"]:
                found.append(self._supplied_passage(label, source))
        return {"passages": found}

    @staticmethod
    def _supplied_passage(label, source):
        return {"label": str(label), "points_to": source["points_to"], "words": source["words"],
                "version": "Supplied original " + source["version_digest"]}

    def _supplied_context(self, db, *, account, matter, label):
        self._owned(db, account, matter)
        chosen = labels.read(label)
        selected = self._a_passage(db, matter, chosen)
        if selected is None:
            raise self._admission_refused("the supplied range was never given in this matter")
        ranges = db.execute("SELECT place FROM passage WHERE matter=? AND kind='S' AND number=?", (matter, chosen.number)).fetchall()
        ordered = sorted((row["place"] for row in ranges), key=lambda place: tuple(map(int, place.split("."))))
        found = []
        for place in ordered:
            sibling = labels.Label("S", chosen.number, place)
            source = self._a_passage(db, matter, sibling)
            if not selected["approved"] or source["approved"]:
                found.append(self._supplied_passage(sibling, source))
        return {"passages": found}

    def _save_calculation(self, db: sqlite3.Connection, *, account: str, matter: str, turn: str,
                          hold: int, step: str, expected_revision: int, trace: str, rests_on: list[str] | None = None) -> Answer:
        row = self._owned_turn(db, account, turn)
        operation = db.execute("SELECT state FROM step WHERE turn=? AND name=?", (turn, step)).fetchone()
        if (row["matter"] != matter or not self._holds(row, hold) or not step.startswith(turn + "/")
                or not operation or operation["state"] != "started"
                or self._goes_by(db, row) != expected_revision or not trace.strip()):
            raise Failure("handover.refused", kind="InboxChanged")
        for earlier in rests_on or ():
            source = self._stands_for(db, matter, earlier)
            if not source or source["document"].split("|")[::2] != [turn, str(expected_revision)]:
                raise refused("H23 save_calculation", "rests_on", f"{earlier} was not worked out since the advocate's last message",
                              "Work it out again, and start from the new result.")
        identity = "|".join((turn, step, str(expected_revision), "calculation-v1"))
        return self._give_one(db, matter, "calculation-v1", kind="C", document=identity,
                              points_to="NM's checked arithmetic", words=trace)

    def _calculation_current(self, db: sqlite3.Connection, *, account: str, matter: str, turn: str,
                             revision: int, label: str) -> Answer:
        self._owned(db, account, matter)
        row = self._owned_turn(db, account, turn)
        if row["matter"] != matter or self._goes_by(db, row) != revision:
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
            db.execute("INSERT INTO passage VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)",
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
        if label[0] in ("P","J","S","D"):
            self._fault_check_values({**found,"edition":found.get("library"),"version":found.get("version_digest")})
        return {"label": label, **found}

    def _stands_for(self, db: sqlite3.Connection, matter: str, label: str) -> Answer | None:
        one = labels.read(label)
        return {"M": self._an_entry, "X": self._a_dispute, "D": self._paper_label}.get(one.kind, self._a_passage)(db, matter, one)

    def _written_in(self, db: sqlite3.Connection, matter: str, label: str, text: str) -> bool:
        """Whether an original source of this matter writes these words. What NM itself said is no source, and neither is an original that
        could not be read, or what the advocate only said in a rehearsal (CR-16)."""
        try:
            source = self._stands_for(db, matter, label)
        except Failure as failure:
            if failure.code not in PAPER_FAILURES:
                raise
            return False
        return bool(source and text.strip() and source["points_to"] not in ("NM's reply", "NM's question", "a dispute", "NM's checked arithmetic")
                    and source.get("rehearsed") != CERTAIN and writes(source, text, printed=from_pages(label)))

    def _is_typed(self, db: sqlite3.Connection, matter: str, label: str) -> bool:
        """Whether code can hold this source to its words: it is no reading of a picture or a recording, and no translation."""
        try:
            source = self._stands_for(db, matter, label)
        except Failure as failure:
            if failure.code not in PAPER_FAILURES:
                raise
            return False
        return not (source and (source.get("read_by_model") or source.get("translation")))

    def _where_written(self, db: sqlite3.Connection, *, account: str, matter: str, texts: list[str], dates: bool = False) -> Answer:
        self._owned(db, account, matter)
        if dates:
            return {"found": [[label for label, source in self._every_original(db, matter) if any(can_name(one, day) for one in wordings(source))]
                              for day in texts], "runs_over": [False for _ in texts]}
        sources = {label: [Wording(one, printed=from_pages(label)) for one in wordings(source)] for label, source in self._every_original(db, matter)}
        found = [[label for label, wording in sources.items() if any(one.writes(text) for one in wording)] for text in texts]
        next_to = [(wording[0], sources[after][0]) for label, wording in sources.items() if (after := str(labels.following(labels.read(label)))) in sources]
        return {"found": found, "runs_over": [not places and any(runs_over(*two, text) for two in next_to) for places, text in zip(found, texts, strict=True)]}

    def _every_original(self, db: sqlite3.Connection, matter: str) -> Iterator[tuple[str, Answer]]:
        """All that NM was given in this matter or opened in the library, each by its label. What NM itself said is no original."""
        for row in db.execute("SELECT number,words FROM entry WHERE matter=? AND whose='message' ORDER BY number", (matter,)):
            yield f"M{row['number']}", {"words": self._unlock(row["words"], matter, "entry", row["number"], "words")}
        for row in db.execute("SELECT id,account,packet FROM paper_intake WHERE matter=? AND state='submitted' ORDER BY order_no", (matter,)):
            try:
                pages = self._current_paper(row, row["account"], matter)["pages"]
            except Failure as failure:
                if failure.code not in PAPER_FAILURES:
                    raise
                records.record_failure(failure, part="matter store")
                continue
            yield from ((page["anchor"], self._page_words(page)) for page in pages)
        for row in db.execute("SELECT kind,number,place,words FROM passage WHERE matter=? AND kind<>'C' ORDER BY kind,number,place", (matter,)):
            yield (str(labels.Label(row["kind"], row["number"], row["place"] or None)),
                   {"words": self._unlock(row["words"], matter, "passage", row["kind"], row["number"], row["place"], "words")})

    def _an_entry(self, db: sqlite3.Connection, matter: str, one: labels.Label) -> Answer | None:
        row = db.execute("SELECT whose, words FROM entry WHERE matter = ? AND number = ?", (matter, one.number)).fetchone()
        rehearsed = self._rehearsed(db, matter).get(one.number) if row and row["whose"] == "message" else None
        return row and {"points_to": THEIRS_IN_REHEARSAL if rehearsed else {"message": THEIR_MESSAGE, "reply": "NM's reply",
                                                                            "question": "NM's question"}[row["whose"]],
                        "words": self._unlock(row["words"], matter, "entry", one.number, "words"), **({"rehearsed": rehearsed} if rehearsed else {})}

    def _a_dispute(self, db: sqlite3.Connection, matter: str, one: labels.Label) -> Answer | None:
        row = db.execute("SELECT version, name FROM dispute WHERE matter = ? AND number = ? ORDER BY version DESC",
                         (matter, one.number)).fetchone()
        return row and {"points_to": "a dispute", "words": self._unlock(row["name"], matter, "dispute", one.number, row["version"], "name")}

    def _a_passage(self, db: sqlite3.Connection, matter: str, one: labels.Label) -> Answer | None:
        tied = (matter, "passage", one.kind, one.number, one.place or "")
        row = db.execute("SELECT held_as, points_to, words, library, qualified_review FROM passage WHERE matter = ? AND kind = ? AND number = ? AND place = ?",
                         (matter, one.kind, one.number, one.place or "")).fetchone()
        if not row:
            return None
        source = {"points_to": self._unlock(row["points_to"], *tied, "points_to"), "words": self._unlock(row["words"], *tied, "words"),
                  "library": row["library"], "document": self._unlock(row["held_as"], *tied, "held_as"), "place": one.place}
        if one.kind == "S":
            metadata = json.loads(source["document"])
            historical = metadata["watermark"] != self._paper_watermark(db, matter)
            if not historical:
                original = db.execute("SELECT id,account,packet FROM paper_intake WHERE matter=? AND id=? AND state='submitted'",
                                      (matter, metadata["paper"])).fetchone()
                try:
                    paper = self._current_paper(original, original["account"], matter) if original else None
                    page = next((page for page in paper["pages"] if page["anchor"] == metadata["locations"][one.place]), None) if paper else None
                    # CR-05: a page may since have been found to say something else.
                    historical = not page or paper["clearance"]["digest"] != metadata["digest"] or source["words"] not in page["text"]
                    if page and read_by_model(page):
                        source["read_by_model"] = True
                except Failure as failure:
                    if failure.code not in PAPER_FAILURES:
                        raise
                    records.record_failure(failure, part="matter store")
                    historical = True
            approved = self._approved_supplied(db, matter, one, row["qualified_review"])
            source.update(document=metadata["paper"], original_anchor=metadata["locations"][one.place], instrument=metadata["instrument"],
                          historical=historical, approved=approved,
                          basis=metadata["basis"], version_digest=metadata["digest"])
            if metadata["evidence"]["kind"] == "assurance":
                source.update(warning_question=metadata["evidence"]["question"], assurance_message=metadata["evidence"]["message"])
            if historical:
                source["points_to"] += " Earlier qualification. Recheck the applicable supplied version before current reliance."
            elif not approved:
                source["points_to"] += " Candidate supplied qualification awaiting independent scope approval."
        return source

    def _approved_supplied(self, db, matter, one, receipt):
        if receipt is None:
            return False
        proof = db.execute("SELECT * FROM review_assessment WHERE matter=? AND receipt=?", (matter, receipt)).fetchone()
        if not proof:
            raise Failure("store.file_damaged", kind="ReviewMissing")
        evidence = self._unlock(proof["evidence"], matter, proof["turn"], receipt)
        def published(issued) -> str:
            projection = json.loads(self._unlock(issued["projection"], matter, "reply", issued["number"], "projection")) if issued["projection"] else None
            return candidate_fingerprint(self._key, matter, proof["turn"], proof["revision"], issued["form"],
                                         self._unlock(issued["words"], matter, "entry", issued["number"], "words"), projection)
        # A turn can have shown its work in parts (CR-09): the reading was of one of them.
        issued = db.execute("SELECT e.number,e.words,r.form,r.projection FROM entry e JOIN reply r ON r.matter=e.matter AND r.number=e.number "
                            "WHERE e.matter=? AND e.turn=? AND e.whose IN ('reply','question') ORDER BY e.number", (matter, proof["turn"])).fetchall()
        if (self._key.fingerprint("review", proof["candidate"], proof["reader"], proof["setting"], evidence) != receipt
                or str(one) not in json.loads(evidence).get("supplied", []) or proof["candidate"] not in map(published, issued)):
            raise Failure("store.file_damaged", kind="ReviewMissing")
        return True

    def _not_opened(self, db: sqlite3.Connection, *, account: str, turn: str, cited: list[str]) -> Answer:
        matter = self._owned_turn(db, account, turn)["matter"]
        found = {one.number: {"label": str(one), "points_to": passage["points_to"]} for one in map(labels.read, cited) if (passage := self._a_passage(db, matter, one))}
        return {"judgments": [one for number, one in found.items() if not self._opened_before(db, matter, turn, number)]}

    def _opened_before(self, db: sqlite3.Connection, matter: str, turn: str, number: int) -> bool:
        """Whether the lead opened this judgment in an earlier turn of the advocate's own work. Of those only one is open at a time, so that a turn that
        is run again is told the same."""
        rows = db.execute("SELECT DISTINCT p.name, p.produced FROM shown s JOIN step p ON p.turn=s.turn AND p.name=s.step JOIN turn t ON t.id=s.turn "
                          "WHERE s.matter=? AND s.label LIKE ? AND s.step LIKE ? AND t.id<>? AND t.purpose='ordinary'",
                          (matter, f"J{number}.%", "%/library/%", turn)).fetchall()
        saved = (self._unlock(row["produced"], matter, "step", row["name"], "produced") for row in rows if row["produced"])
        return any(json.loads(one)["tool"] == "read_exactly" for one in saved if one.startswith('{"receipt":'))

    def _shown(self, db: sqlite3.Connection, *, account: str, matter: str, turn: str, step: str, labels: list[str]) -> Answer:
        for one in labels:
            self._resolve(db, account=account, matter=matter, label=one)
        if self._owned_turn(db, account, turn)["matter"] != matter:
            raise refused("H23 shown", "turn", "this turn is of another matter", "Name the matter's own turn.")
        db.executemany("INSERT INTO shown VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING", [(matter, one, turn, step, moment_now()) for one in labels])
        return {}
