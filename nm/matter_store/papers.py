"""P5 owner of quarantined bytes, their one-time submission and local disposal."""
from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import re
import sqlite3
import wave
from datetime import timedelta
from functools import partial

from nm.matter_store.cards import H3, H7, H44, H45, PAPER_COMMANDS, PAPER_FAILURES
from nm.matter_store.shared import Answer, Shared, moment_now
from nm.paper_reader import MESSAGE, PAPERS, PART, MediaReading, Reader, read_by_model
from nm.shared import clock, identifiers
from nm.shared.cards import Card
from nm.shared.failures import Failure
from nm.shared.hidden import without_hidden


#: The longest name of a file that is kept: as long as computers let one be.
NAME = 255


class Papers(Shared):
    def _paper_commands(self, reader: Reader | None) -> None:
        self._reader = reader
        if reader is not None:
            reader.fault_guard=self._fault_check_values
        self.view_current = self._reads(H3, "view_current", self._view_current)
        self.view_open = self._writes(H3, "view_open", self._view_open)
        self.view_close = self._writes(H3, "view_close", self._view_close)
        set_commands = {"paper_wait":self._park_waiting,"paper_set_start": self._set_start, "paper_set_cancel": self._set_cancel, "paper_set_submit": self._set_submit}
        for task in PAPER_COMMANDS:
            setattr(self, task, self._writes(H3, task, set_commands.get(task, partial(self._stage, task))))
        self.paper_pages = self._reads(H7, "paper_pages", self._paper_pages)
        self.paper_originals = self._reads(H44, "paper_originals", self._paper_originals)
        self.reread_translation = self._writes(H45, "reread_translation", self._reread_translation)
        self.papers_waiting = self._reads(H45, "papers_waiting", self._papers_waiting)
        self.paper_waiting_item = self._reads(H45, "paper_waiting_item", self._paper_waiting_item)
        self.papers_read = self._writes(H45, "papers_read", self._papers_read)
        self.paper_looked = self._writes(H45, "paper_looked", self._paper_looked)

    @staticmethod
    def _view_current(db, *, account, browser):
        row = db.execute("SELECT account,view,matter FROM browser_view WHERE browser=?", (browser,)).fetchone()
        if row and row["account"] != account:
            raise Failure("access.not_yours")
        return {"view": row["view"] if row else None, "matter": row["matter"] if row else None}

    def _view_open(self, db, *, account, browser, matter, operation, previous=None):
        if matter != "new":
            self._owned(db, account, matter)
        row = db.execute("SELECT * FROM browser_view WHERE browser=?", (browser,)).fetchone()
        if row and row["account"] == account and row["operation"] == operation:
            repeated = self._key.fingerprint("command scope", browser, account, matter, str(row["generation"]), operation, previous or "")
            if row["matter"] != matter or row["view"] != repeated or row["expires"] <= moment_now():
                raise Failure("access.not_yours")
            return {"view": row["view"]}
        if (row and (row["account"] != account or row["view"] != previous)) or (not row and previous is not None):
            raise Failure("access.not_yours")
        # Supersede the previous command generation and dispose of its staging
        # bytes in the same P5 transaction. No reliance on a browser cancel.
        if row:
            self._retire_uploads(db, account, row["view"])
        db.execute("UPDATE paper_intake SET state='cancelled',packet=NULL WHERE state IN ('started','received','cleared') "
                   "AND binding IN (SELECT view FROM browser_view WHERE expires<=?)", (moment_now(),))
        db.execute("DELETE FROM browser_view WHERE browser<>? AND expires<=?", (browser, moment_now()))
        generation = row["generation"] + 1 if row else 1
        view = self._key.fingerprint("command scope", browser, account, matter, str(generation), operation, previous or "")
        expires = clock.written(clock.now() + timedelta(hours=12))
        db.execute("INSERT INTO browser_view VALUES (?,?,?,?,?,?,?) ON CONFLICT(browser) DO UPDATE SET "
                   "matter=excluded.matter,view=excluded.view,generation=excluded.generation,operation=excluded.operation,expires=excluded.expires",
                   (browser, account, matter, view, generation, operation, expires))
        return {"view": view}

    def _view_close(self, db, *, account, browser):
        row = db.execute("SELECT view FROM browser_view WHERE browser=? AND account=?", (browser, account)).fetchone()
        if row:
            self._retire_uploads(db, account, row["view"])
            db.execute("DELETE FROM browser_view WHERE browser=? AND account=?", (browser, account))
        return {}

    @staticmethod
    def _retire_uploads(db, account, binding):
        db.execute("UPDATE paper_intake SET state='cancelled',packet=NULL WHERE account=? AND binding=? "
                   "AND state IN ('started','received','cleared')", (account, binding))

    def _answered(self, db: sqlite3.Connection, given: Answer, request: str, card: Card, task: str) -> Answer | None:
        answer = super()._answered(db, given, request, card, task)
        if answer and task in PAPER_COMMANDS and answer["state"] in ("started", "received", "cleared", "dictated"):
            # A historical part receipt confers no authority after disposal or expiry.
            for paper in answer.get("papers", [answer.get("paper")]):
                row = db.execute("SELECT state,expires,packet FROM paper_intake WHERE id=? AND account=? AND matter=?",
                                 (paper, given["account"], given["matter"])).fetchone()
                if not row or row["expires"] <= moment_now() or row["state"] not in ("started", "received", "cleared"):
                    raise Failure("access.not_yours")
                if task == "paper_dictate" and answer["state"] == "dictated":
                    if row["state"] != "cleared" or row["packet"] is None:
                        raise Failure("access.not_yours")
                    payload = json.loads(self._unlock(row["packet"], given["account"], paper, "quarantine"))
                    draft = payload.get("dictation")
                    if not isinstance(draft, str):
                        raise Failure("access.not_yours")
                    answer = {**answer, "text": draft}
        return answer

    def _start_files(self, db, *, account, matter, binding, expected_revision, files):
        if self._reader is None:
            raise Failure("access.not_yours")
        if expected_revision != (0 if matter == "new" else self._inbox_revision(db, matter)):
            raise Failure("handover.refused", kind="InboxChanged")
        if not files:
            raise Failure("handover.refused")
        for why, refused in (("PaperMany", len(files) > PAPERS), ("PaperTwice", len({one["digest"] for one in files}) != len(files)),
                             ("PaperTogether", sum(one["length"] for one in files) > MESSAGE)):
            if refused:
                raise Failure("handover.refused", kind=why)
        db.execute("DELETE FROM paper_intake WHERE state NOT IN ('submitted','waiting') AND expires<=?", (moment_now(),))
        self._retire_uploads(db, account, binding)
        papers = [identifiers.new("paper") for _ in files]
        root = papers[0] if len(papers) == 1 else identifiers.new("paper")
        expires = clock.written(clock.now() + timedelta(minutes=15))
        for ordinal, (paper, spec) in enumerate(zip(papers, files), 1):
            scope = [account, matter, binding, expected_revision, spec["length"], spec["digest"]]
            packet = self._lock(json.dumps({"scope": scope, "data": "", **self._called_there(spec.get("name"))}), account, paper, "quarantine")
            db.execute("INSERT INTO paper_intake VALUES (?, ?, ?, 'started', ?, ?, ?, ?, ?, NULL)",
                       (paper, account, matter, expires, packet, binding, root, ordinal))
        return {"root": root, "papers": papers, "state": "started"}

    @staticmethod
    def _called_there(name):
        """CR-28: what a file is called on the advocate's computer, on one line and without what nobody can see. It is no reason to refuse a paper."""
        name = " ".join(without_hidden(name or "").split())[:NAME].strip()
        return {"name": name} if name else {}

    def _set_start(self, db, **given):
        return self._start_files(db, **given)

    @staticmethod
    def _bundle(db, account, matter, binding, root):
        rows = db.execute("SELECT * FROM paper_intake WHERE bundle=? AND account=? AND matter=? AND binding=? ORDER BY ordinal",
                          (root, account, matter, binding)).fetchall()
        if not rows or any(row["expires"] <= moment_now() or row["state"] in ("submitted","waiting") for row in rows):
            raise Failure("access.not_yours")
        return rows

    def _set_cancel(self, db, *, account, matter, binding, expected_revision, root):
        rows = self._bundle(db, account, matter, binding, root)
        for row in rows:
            if row["state"] != "infected":
                self._dispose(db, account, row["id"], "cancelled")
        return {"root": root, "state": "cancelled"}

    def _set_submit(self, db, *, account, matter, binding, expected_revision, root, papers, words, effort="medium"):
        rows = self._bundle(db, account, matter, binding, root)
        if list(papers) != [row["id"] for row in rows]:
            raise Failure("handover.refused")
        return {"root": root, **self._submit_files(db, account, matter, binding, expected_revision, words, rows, effort)}

    def _park_waiting(self,db,*,account,matter,binding,expected_revision,root,papers):
        if matter=="new" or self._reader is None:
            raise Failure("access.not_yours")
        self._owned(db,account,matter)
        if expected_revision!=self._inbox_revision(db,matter):
            raise Failure("handover.refused",kind="InboxChanged")
        rows=self._bundle(db,account,matter,binding,root)
        if list(papers)!=[row["id"] for row in rows] or any(row["state"]!="cleared" for row in rows):
            raise Failure("upload.unchecked")
        for row in rows:
            payload=json.loads(self._unlock(row["packet"],account,row["id"],"quarantine"))
            data=base64.b64decode(payload["data"],validate=True)
            if payload["scope"]!=[account,matter,binding,expected_revision,len(data),hashlib.sha256(data).hexdigest()]:
                raise Failure("access.not_yours")
            # Clearance was obtained at finalise. No semantic reading here.
            db.execute("UPDATE paper_intake SET state='waiting' WHERE id=?",(row["id"],))
        self._next_change(db,matter)
        return {"root":root,"state":"waiting"}

    def _read_waiting(self,db,account,matter):
        rows=db.execute("SELECT * FROM paper_intake WHERE account=? AND matter=? AND state='waiting' ORDER BY expires,bundle,ordinal",
                        (account,matter)).fetchall()
        if not rows:
            return []
        if self._reader is None:
            raise Failure("paper.unreadable_now")
        read=[]
        for row in rows:
            paper=row["id"]
            payload=json.loads(self._unlock(row["packet"],account,paper,"quarantine"))
            data=base64.b64decode(payload["data"],validate=True)
            digest=hashlib.sha256(data).hexdigest()
            if payload["scope"][:3]!=[account,matter,row["binding"]] or payload["scope"][4:]!=[len(data),digest]:
                raise Failure("access.not_yours")
            if self._reader.check(data,digest)!=payload["clearance"]:
                raise Failure("upload.unchecked")
            pages=self._reader.read(data,payload["clearance"])
            self._check_audio_ranges(data,pages)
            read.append((paper,payload,pages))
        return read

    def _check_audio_ranges(self, data, pages):
        # A recording read on the live route (DR-046) keeps no copy of each part's sound to check against its original.
        if data[:4] != b"RIFF" or data[8:12] != b"WAVE" or not any("audio" in page for page in pages):
            return
        try:
            with wave.open(io.BytesIO(data), "rb") as original:
                channels, width, rate, total = (original.getnchannels(), original.getsampwidth(),
                                                original.getframerate(), original.getnframes())
                frames = original.readframes(total)
            stride = channels * width
            size = rate * self._reader.segment_seconds
            overlap = rate * self._reader.overlap_ms // 1000
            starts = range(0, total, size)
            if not total or len(frames) != total * stride or len(pages) != len(starts):
                raise ValueError
            for start, page in zip(starts, pages):
                end = min(start + size, total)
                if (page["start_frame"], page["end_frame"], page["sample_rate"],
                    page["context_start"], page["context_end"]) != (
                    start, end, rate, max(0, start - overlap), min(total, end + overlap)):
                    raise ValueError
                with wave.open(io.BytesIO(base64.b64decode(page["audio"], validate=True)), "rb") as clip:
                    if (clip.getnchannels(), clip.getsampwidth(), clip.getframerate(), clip.getnframes()) != (
                            channels, width, rate, end - start):
                        raise ValueError
                    if clip.readframes(end - start) != frames[start * stride:end * stride]:
                        raise ValueError
        except (ValueError, TypeError, KeyError, wave.Error, EOFError, binascii.Error):
            raise Failure("paper.unreadable_now") from None

    def _submit_files(self, db, account, matter, binding, expected_revision, words, rows, effort="medium"):
        if self._reader is None:
            raise Failure("access.not_yours")
        if expected_revision != (0 if matter == "new" else self._inbox_revision(db, matter)):
            raise Failure("handover.refused", kind="InboxChanged")
        originals = []
        for row in rows:
            if row["state"] != "cleared" or row["packet"] is None:
                raise Failure("upload.unchecked")
            paper = row["id"]
            payload = json.loads(self._unlock(row["packet"], account, paper, "quarantine"))
            data = base64.b64decode(payload["data"], validate=True)
            digest = hashlib.sha256(data).hexdigest()
            if payload["scope"] != [account, matter, binding, expected_revision, len(data), digest]:
                raise Failure("access.not_yours")
            try:
                if self._reader.check(data, digest) != payload["clearance"]:
                    raise Failure("upload.unchecked")
            except Failure as fault:
                if fault.code == "upload.malware":
                    self._dispose(db, account, paper, "infected")
                    return {"state": "infected"}
                raise
            originals.append((paper, payload, data))
        # Every file has current clearance and exact immutable bytes before
        # invoking any reader. No append until all selected originals return.
        read = []
        for paper, payload, data in originals:
            try:
                pages = payload["pages"] if "pages" in payload else self._reader.read(data, payload["clearance"])
                self._check_audio_ranges(data, pages)
            except Failure as fault:
                if fault.code == "upload.malware":
                    self._dispose(db, account, paper, "infected")
                    return {"state": "infected"}
                raise
            read.append((paper, payload, pages))
        result = self._send(db, account=account, matter=matter, words=words, expected_revision=expected_revision, with_papers=True,
                            effort=effort)
        matter = result["matter"]
        self._attach_read_papers(db,account,matter,int(result["entry"][1:]),read)
        return {"state": "submitted", "entry": result["entry"], "matter": matter, "turn": result["turn"]}

    def _attach_read_papers(self,db,account,matter,revision,read):
        ordinal = db.execute("SELECT coalesce(max(order_no),0) FROM paper_intake WHERE matter=? AND state='submitted'",(matter,)).fetchone()[0]
        there = self._there_already(db, account, matter, {payload["clearance"]["digest"] for _, payload, _ in read})
        for paper, payload, pages in read:
            digest, name = payload["clearance"]["digest"], payload.get("name")
            if digest in there:
                self._came_again(db, account, matter, there[digest], paper, revision, name, pages)
                continue
            ordinal += 1
            there[digest] = paper
            for index, page in enumerate(pages, 1):
                page["anchor"] = f"D{ordinal}.{index}"
                if "translation" in page:
                    page["translation"]["revision"] = revision
            saved = {"data": payload["data"], "clearance": payload["clearance"], "pages": pages,
                     "submitted_revision": revision, **({"name": name} if name else {})}
            locked = self._lock(json.dumps(saved), account, matter, paper, "evidence")
            db.execute("UPDATE paper_intake SET state='submitted',matter=?,packet=?,order_no=? WHERE id=?", (matter, locked, ordinal, paper))

    def _there_already(self, db, account, matter, digests):
        """CR-28: which of these files the matter has, the same to the last byte. One that cannot be opened now is as good as not there: its fresh copy
        then comes as a paper of its own, and sending it again stays a way out."""
        found = {}
        for row in db.execute("SELECT id,packet FROM paper_intake WHERE account=? AND matter=? AND state='submitted' ORDER BY order_no", (account, matter)):
            digest = json.loads(self._unlock(row["packet"], account, matter, row["id"], "evidence"))["clearance"]["digest"]
            if digest not in digests or digest in found:
                continue
            try:
                self._current_paper(row, account, matter)
            except Failure as failure:
                if failure.code not in PAPER_FAILURES:
                    raise
                continue
            found[digest] = row["id"]
        return found

    def _came_again(self, db, account, matter, paper, copy, revision, name, pages):
        """CR-28: a file that is there already is not given twice. It keeps its labels, and with it is kept when it came again and what it was called then.
        A page that no model could read is left for a model once more: sending the paper again was always the way to that."""
        packet = db.execute("SELECT packet FROM paper_intake WHERE id=?", (paper,)).fetchone()["packet"]
        saved = json.loads(self._unlock(packet, account, matter, paper, "evidence"))
        if name:
            saved.setdefault("name", name)
        saved.setdefault("again", []).append({"revision": revision, **({"name": name} if name and name != saved["name"] else {})})
        if len(pages) == len(saved["pages"]):
            saved["pages"] = [fresh | {"anchor": page["anchor"]} if page["status"] == "unread" and "waiting" not in page and "waiting" in fresh else page
                              for page, fresh in zip(saved["pages"], pages)]
        db.execute("UPDATE paper_intake SET packet=? WHERE id=?", (self._lock(json.dumps(saved), account, matter, paper, "evidence"), paper))
        bundle = db.execute("DELETE FROM paper_intake WHERE id=? RETURNING bundle", (copy,)).fetchone()["bundle"]
        rest = db.execute("SELECT id FROM paper_intake WHERE bundle=? ORDER BY ordinal", (bundle,)).fetchall()
        for ordinal, row in enumerate(rest, 1):
            db.execute("UPDATE paper_intake SET ordinal=? WHERE id=?", (ordinal, row["id"]))

    def _stage(self, task: str, db: sqlite3.Connection, *, account: str, matter: str, binding: str,
               expected_revision: int, length: int, digest: str, paper: str | None = None,
               position: int | None = None, chunk: str | None = None, words: str | None = None, effort: str = "medium",
               name: str | None = None) -> Answer:
        if self._reader is None:
            raise Failure("access.not_yours")
        scope = [account, matter, binding, expected_revision, length, digest]
        if task != "paper_cancel" and expected_revision != (0 if matter == "new" else self._inbox_revision(db, matter)):
            raise Failure("handover.refused", kind="InboxChanged")
        # A staging lifetime cannot be extended by retries. Unsubmitted bytes
        # are never served. Remove abandoned material on the next staging write.
        db.execute("DELETE FROM paper_intake WHERE state NOT IN ('submitted','waiting') AND expires <= ?", (moment_now(),))
        if task == "paper_start":
            root = self._start_files(db, account=account, matter=matter, binding=binding, expected_revision=expected_revision,
                                     files=[{"length": length, "digest": digest, "name": name}])
            return {"paper": root["papers"][0], "state": "started"}

        row = db.execute("SELECT * FROM paper_intake WHERE id=? AND account=? AND matter=?", (paper, account, matter)).fetchone()
        if not row or row["state"] in ("submitted","waiting") or row["packet"] is None:
            raise Failure("access.not_yours")
        payload = json.loads(self._unlock(row["packet"], account, paper, "quarantine"))
        if payload["scope"] != scope:
            raise Failure("access.not_yours")
        if task == "paper_cancel":
            if row["bundle"] != paper:
                raise Failure("handover.refused")
            return self._dispose(db, account, paper, "cancelled")
        data = base64.b64decode(payload["data"], validate=True)
        if task == "paper_part":
            if row["state"] not in ("started", "received") or len(data) != position * PART:
                raise Failure("handover.refused")
            try:
                piece = base64.b64decode(chunk, validate=True)
            except (binascii.Error, ValueError):
                raise Failure("handover.refused") from None
            if not piece or len(piece) != min(PART, length - len(data)):
                raise Failure("handover.refused")
            payload["data"] = base64.b64encode(data + piece).decode("ascii")
            state = "received"
        else:
            if len(data) != length or hashlib.sha256(data).hexdigest() != digest:
                raise Failure("handover.refused")
            if task == "paper_finalise" and row["state"] == "received":
                try:
                    payload["clearance"] = self._reader.check(data, digest)
                    if self._reader.deferred:
                        # CR-31: what code can read of an advocate's own paper is read here, one paper at a time and before the message is
                        # sent. A paper that NM cannot take is then refused by itself, while the page still knows it by its name.
                        payload["pages"] = self._reader.read(data, payload["clearance"])
                except Failure as fault:
                    if fault.code == "upload.malware":
                        return self._dispose(db, account, paper, "infected")
                    raise
                state = "cleared"
            elif task == "paper_dictate" and row["state"] == "cleared":
                if "dictation" in payload:
                    raise Failure("handover.refused")
                if row["bundle"] != paper or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
                    raise Failure("paper.kind_not_read")
                try:
                    segments = self._reader.read(data, payload["clearance"])
                    self._check_audio_ranges(data, segments)
                except Failure as fault:
                    if fault.code == "upload.malware":
                        return self._dispose(db, account, paper, "infected") | {"cost": 0}
                    raise
                # No real provider or allowance effect. This local evaluation
                # draft stays bound to the current staging identity until the
                # advocate explicitly cancels it or submits an ordinary message.
                text = "\n".join(segment["text"] if segment["status"] == "read" else "[Unclear recording; verify the original]"
                                 for segment in segments)
                payload["dictation"] = text
                packet = self._lock(json.dumps(payload), account, paper, "quarantine")
                db.execute("UPDATE paper_intake SET packet=? WHERE id=?", (packet, paper))
                return {"paper": paper, "state": "dictated", "text": text, "cost": 0}
            elif task == "paper_submit" and row["state"] == "cleared":
                if row["bundle"] != paper:
                    raise Failure("handover.refused")
                return {"paper": paper, **self._submit_files(db, account, matter, binding, expected_revision, words, [row], effort)}
            else:
                raise Failure("handover.refused")
        packet = self._lock(json.dumps(payload), account, paper, "quarantine")
        db.execute("UPDATE paper_intake SET state=?,packet=? WHERE id=?", (state, packet, paper))
        return {"paper": paper, "state": state}

    @staticmethod
    def _dispose(db: sqlite3.Connection, account: str, paper: str, state: str) -> Answer:
        db.execute("UPDATE paper_intake SET state=?,packet=NULL WHERE id=? AND account=?", (state, paper, account))
        return {"paper": paper, "state": state}

    def _paper_pages(self, db: sqlite3.Connection, *, account: str, matter: str) -> Answer:
        return self._their_pages(db, account, matter, self._papers_of(db, account, matter, lambda number: True))

    def _paper_originals(self, db: sqlite3.Connection, *, account: str, matter: str, stood: str | None = None) -> Answer:
        """The same with the list that leads through them (CR-28), for the matter as it is, or as it stood for a later reading (CR-17)."""
        belongs = self._stood(db, account, matter, stood)
        found = self._papers_of(db, account, matter, belongs)
        listed = self._listed(db, matter, found, belongs)
        return {**self._their_pages(db, account, matter, found), **({"listed": listed} if listed else {})}

    def _papers_of(self, db, account, matter, belongs):
        """The matter's papers in their order, each opened and checked, without the bytes of its file."""
        self._owned(db, account, matter)
        found = []
        for row in db.execute("SELECT id,order_no,packet FROM paper_intake WHERE account=? AND matter=? AND state='submitted' ORDER BY order_no",
                              (account, matter)):
            saved = self._current_paper(row, account, matter)
            if belongs(saved.get("submitted_revision") or 0):
                found.append({name: value for name, value in saved.items() if name != "data"} | {"paper": row["id"], "number": row["order_no"]})
        return found

    def _their_pages(self, db, account, matter, found):
        papers = [{"paper": one["paper"], "pages": one["pages"], **({"revision": one["submitted_revision"]} if "submitted_revision" in one else {})}
                  for one in found]
        waiting=db.execute("SELECT count(*) FROM paper_intake WHERE account=? AND matter=? AND state='waiting'",(account,matter)).fetchone()[0]
        return {"papers":papers,"gaps":self._documentary_gaps(papers),**({"waiting":waiting} if waiting else {})}

    @staticmethod
    def _documentary_gaps(papers):
        # A visible reference is a candidate for missing material. Only an
        # independently resolved reading may establish that it really is missing.
        pages = [page for paper in papers for page in paper["pages"] if page["status"] == "read"]
        headings = {name.upper() for page in pages for name in re.findall(r"(?im)^\s*annexure\s+([A-Z0-9-]+)\s*(?:\n|$)", page["text"])}
        gaps = []
        for page in pages:
            for name in dict.fromkeys(re.findall(r"(?i)\bannexure\s+([A-Z0-9-]+)\b", page["text"])):
                if name.upper() not in headings:
                    gaps.append({"anchor": page["anchor"], "reference": "Annexure " + name})
        groups = {}
        for paper in papers:
            for page in paper["pages"]:
                if page["status"] != "read":
                    continue
                numbers = re.findall(r"(?im)^\s*(?:([A-Z][A-Z0-9-]+)\s+)?page\s+(\d+)(?:\s+of\s+(\d+))?\s*$", page["text"])
                if len(numbers) == 1:
                    group, number, count = numbers[0]
                    groups.setdefault(group.upper() or paper["paper"], []).append((int(number), int(count) if count else None, page["anchor"]))
        for printed in groups.values():
            numbers = {number for number, _, _ in printed}
            ends = {count for _, count, _ in printed if count is not None}
            if len(ends) == 1 and 1 <= next(iter(ends)) <= 1000:
                expected = set(range(1, next(iter(ends)) + 1))
            else:
                # A large or conflicting printed count is itself uncertain.
                # Keep the visible positions without constructing an unbounded list.
                first, last = min(numbers), max(numbers)
                expected = set(range(first, last + 1)) if last - first <= 1000 else set()
            for missing in sorted(expected - numbers):
                gaps.append({"anchor": printed[0][2], "reference": f"Printed page {missing}"})
        return gaps

    def _current_paper(self, row, account, matter):
        if self._reader is None:
            raise Failure("upload.unchecked")
        saved = json.loads(self._unlock(row["packet"], account, matter, row["id"], "evidence"))
        data = base64.b64decode(saved["data"], validate=True)
        proof = saved["clearance"]
        self._fault_check_values({"digest":proof["digest"],"reader":proof["reading"],"method":[proof["reading"],proof["scanner"]],
                                  "policy":proof["policy"],"version":[page.get("translation",{}).get("version") for page in saved["pages"]]})
        if self._reader.check(data, proof["digest"]) != proof:
            raise Failure("upload.unchecked")
        self._check_audio_ranges(data, saved["pages"])
        return saved

    def _held_matter(self, db, account, turn, hold):
        row = self._owned_turn(db, account, turn)
        if not self._holds(row, hold):
            raise Failure("handover.refused", kind="InboxChanged")
        return row["matter"]

    def _submitted(self, db, account, matter, paper):
        row = db.execute("SELECT id,packet FROM paper_intake WHERE id=? AND account=? AND matter=? AND state='submitted'",
                         (paper, account, matter)).fetchone()
        if not row:
            raise Failure("access.not_yours")
        return self._current_paper(row, account, matter)

    def _papers_waiting(self, db, *, account, turn, hold, again=False):
        matter = self._held_matter(db, account, turn, hold)
        waiting = []
        if self._reader is None or not self._reader.deferred:
            return {"waiting": waiting}
        for row in db.execute("SELECT id,packet FROM paper_intake WHERE account=? AND matter=? AND state='submitted' ORDER BY order_no",
                              (account, matter)):
            saved = self._current_paper(row, account, matter)
            waiting += [{"paper": row["id"], "anchor": page["anchor"], "kind": kind} for page in saved["pages"]
                        if (kind := (None if page.get("looked") else read_by_model(page)) if again else page.get("waiting"))]
        return {"waiting": waiting}

    def _paper_waiting_item(self, db, *, account, turn, hold, paper, anchor, again=False):
        saved = self._submitted(db, account, self._held_matter(db, account, turn, hold), paper)
        index, page = next(((index, page) for index, page in enumerate(saved["pages"]) if page["anchor"] == anchor), (None, {}))
        kind = read_by_model(page) if again else page.get("waiting")
        if not kind:
            raise Failure("handover.refused", kind="InboxChanged")
        data = base64.b64decode(saved["data"], validate=True)
        if kind == "page":
            return {"image": base64.b64encode(self._reader.picture(data, saved["clearance"], index)).decode("ascii")}
        return {"recording": base64.b64encode(self._reader.recording(data, saved["clearance"], page)).decode("ascii")}

    def _papers_read(self, db, *, account, turn, hold, paper, readings):
        matter = self._held_matter(db, account, turn, hold)
        saved = self._submitted(db, account, matter, paper)
        places = {page["anchor"]: (index, page) for index, page in enumerate(saved["pages"])}
        data = base64.b64decode(saved["data"], validate=True)
        for reading in readings:
            index, page = places.get(reading["anchor"], (None, None))
            if page is None or "waiting" not in page:
                raise Failure("handover.refused", kind="InboxChanged")
            # The page's picture is made again here from its original, rather than taken from the worker, so that it is the page's own.
            image = (base64.b64encode(self._reader.picture(data, saved["clearance"], index)).decode("ascii")
                     if page["waiting"] == "page" else None)
            self._reader.fill(page, MediaReading(reading["text"], reading["status"], reading.get("reason") or None),
                              saved["clearance"]["digest"], index, image)
            self._reader.hold_to_file(page, data, saved["clearance"], index)
            if "translation" in page:
                page["translation"]["revision"] = saved["submitted_revision"]
        locked = self._lock(json.dumps(saved), account, matter, paper, "evidence")
        db.execute("UPDATE paper_intake SET packet=? WHERE id=?", (locked, paper))
        return {"read": len(readings)}

    def _paper_looked(self, db, *, account, turn, hold, paper, anchor, text=None, doubts=None, by_hand=None):
        """CR-05: what a second look at a page or part of a recording came to, kept with it, so that it is not looked at again. A first
        reading that was unsure of something on the page is then no longer unusable as a whole: what is still in doubt is told by its place."""
        matter = self._held_matter(db, account, turn, hold)
        saved = self._submitted(db, account, matter, paper)
        index, page = next(((index, page) for index, page in enumerate(saved["pages"]) if page["anchor"] == anchor), (None, {}))
        if not read_by_model(page):
            raise Failure("handover.refused", kind="InboxChanged")
        if page.get("looked"):
            return {"looked": True}
        if text or (page["status"] == "uncertain" and page["text"].strip()):
            self._reader.replace(page, text or page["text"], saved["clearance"]["digest"], index)
            if "translation" in page:
                page["translation"]["revision"] = saved["submitted_revision"]
        if doubts:
            page["alternatives"] = [*page.get("alternatives", []), *map(without_hidden, doubts)]
        if by_hand:
            page["by_hand"] = [*map(without_hidden, by_hand)]
        page["looked"] = True
        db.execute("UPDATE paper_intake SET packet=? WHERE id=?", (self._lock(json.dumps(saved), account, matter, paper, "evidence"), paper))
        return {"looked": True}

    def _reread_translation(self, db, *, account, turn, hold, step, expected_revision, label, expected_version):
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]
        pending = db.execute("SELECT turn,step FROM inbox WHERE matter=? AND entry=?", (matter, expected_revision)).fetchone()
        operation = db.execute("SELECT matter,state FROM step WHERE turn=? AND name=?", (turn, step)).fetchone()
        parts = step.split("/")
        if (not self._holds(row, hold) or self._inbox_revision(db, matter) != expected_revision
                or not pending or pending["turn"] != turn or not pending["step"]
                or not pending["step"].startswith(turn + "/lead/")
                or len(parts) != 4 or parts[:2] != [turn, "library"]
                or not all(part.isdecimal() and int(part) > 0 for part in parts[2:])
                or not operation or operation["matter"] != matter or operation["state"] != "started"
                or db.execute("SELECT 1 FROM review_assessment WHERE turn=? AND revision=?", (turn, expected_revision)).fetchone()):
            raise Failure("handover.refused", kind="InboxChanged")
        lead_step = identifiers.step_name(turn, "lead", parts[2])
        handed = db.execute("SELECT state,produced FROM step WHERE turn=? AND name=? AND matter=?", (turn, lead_step, matter)).fetchone()
        try:
            if not handed or handed["state"] != "done" or int(pending["step"].rsplit("/", 1)[1]) > int(parts[2]):
                raise ValueError
            asks = json.loads(self._unlock(handed["produced"], matter, "step", lead_step, "produced"))["asks"]
            ask = asks[int(parts[3])-1]
            if ask["tool"] != "reread_translation" or json.loads(ask["given"]) != {"label": label, "expected_version": expected_version}:
                raise ValueError
        except (KeyError, ValueError, TypeError, IndexError):
            raise Failure("handover.refused", kind="InboxChanged") from None
        original = label.split(".")[0]
        paper = db.execute("SELECT id,packet FROM paper_intake WHERE account=? AND matter=? AND state='submitted' AND order_no=?",
                           (account, matter, int(original[1:]))).fetchone()
        if not paper:
            raise Failure("access.not_yours")
        saved = self._current_paper(paper, account, matter)
        page = next((one for one in saved["pages"] if one["anchor"] == label), None)
        current = page.get("translation") if page else None
        if not current:
            raise Failure("handover.refused", kind="InboxChanged")
        checks = saved.setdefault("translation_checks", {})
        earlier = checks.get(label)
        if earlier and earlier["revision"] == expected_revision:
            if current["version"] != earlier["current"] or expected_version not in (earlier["previous"], earlier["current"]):
                raise Failure("handover.refused", kind="InboxChanged")
            return {"label": label, "version": current["version"], "checked_revision": expected_revision, "translation": current}
        if current["version"] != expected_version or current["revision"] >= expected_revision:
            raise Failure("handover.refused", kind="InboxChanged")
        data = base64.b64decode(saved["data"], validate=True)
        fresh = self._reader.reread(data, saved["clearance"], saved["pages"].index(page), page)
        derived = {"anchor", "translation", "prior_translations", "quote"}
        if ({key: value for key, value in fresh.items() if key not in derived}
                != {key: value for key, value in page.items() if key not in derived} or not fresh.get("translation")):
            raise Failure("paper.unreadable_now")
        revised = fresh["translation"]
        checks[label] = {"revision": expected_revision, "previous": current["version"], "current": revised["version"], "step": step}
        if revised["version"] != current["version"]:
            page.setdefault("prior_translations", []).append(current)
            page["translation"] = revised | {"revision": expected_revision}
        packet = self._lock(json.dumps(saved), account, matter, paper["id"], "evidence")
        db.execute("UPDATE paper_intake SET packet=? WHERE id=?", (packet, paper["id"]))
        return {"label": label, "version": page["translation"]["version"], "checked_revision": expected_revision, "translation": page["translation"]}

    def _paper_label(self, db, matter, one, to_open=False):
        """What a page of the advocate's papers stands for. One whose reading is uncertain is no evidence, but it can still be named and opened."""
        row = db.execute("SELECT id,account,packet FROM paper_intake WHERE matter=? AND state='submitted' AND order_no=?",
                         (matter, one.number)).fetchone()
        if row:
            saved = self._current_paper(row, row["account"], matter)
            for page in saved["pages"]:
                if page["anchor"] == str(one):
                    if page["status"] != "read" and "translation" not in page and not to_open:
                        raise Failure("paper.unreadable_now")
                    if "audio" in page:
                        place = f"recording frames {page['start_frame']} to {page['end_frame']} (exclusive) at {page['sample_rate']} Hz"
                    elif "start_frame" in page:
                        place = "recording, " + " to ".join(f"{at // 60}:{at % 60:02}" for at in
                                                            (page[end] // page["sample_rate"] for end in ("start_frame", "end_frame")))
                    else:
                        place = f"page {one.place}"
                    result = {"points_to": f"the advocate's paper {one.number}, {place}", **self._page_words(page)}
                    if "submitted_revision" in saved:
                        result["submitted_revision"] = saved["submitted_revision"]
                    return result
        return None

    @staticmethod
    def _page_words(page):
        """What a page, or a part of a recording, says, and whether that is a model's reading of it rather than words typed there."""
        return {"words": page["text"], **({"readings": page["alternatives"]} if page.get("alternatives") else {}),
                **({"translation": page["translation"], "reading_status": page["status"]} if "translation" in page else {}),
                **({"read_by_model": True} if read_by_model(page) else {})}

    def _paper_page(self, db, account, matter, one):
        row = db.execute("SELECT id,packet FROM paper_intake WHERE account=? AND matter=? AND state='submitted' AND order_no=?",
                         (account, matter, one.number)).fetchone()
        if row is None:
            raise Failure("access.not_yours")
        saved = self._current_paper(row, account, matter)
        for page in saved["pages"]:
            if page["anchor"] == str(one):
                return page
        raise Failure("access.not_yours")
