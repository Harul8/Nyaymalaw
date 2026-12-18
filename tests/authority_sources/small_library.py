"""A small library, made for the tests in the shape of the real one, which no test reads (docs/03_design/part-10-authority-sources.md, section 7).
Every Act, judgment and party in it is invented.
"""
import hashlib
import json
import sqlite3

import bm25s
import faiss
import numpy as np

from nm import matter_store
from nm.authority_sources import Library
from nm.authority_sources.meaning import MODEL
from nm.shared import identifiers
from standins import matter_store as standin

#: What the stand-in for the model of meanings knows: words that mean one thing.
MEANINGS = (("notice", "intimation"), ("email", "electronic", "mail"), ("rent", "hire"), ("lease", "tenancy", "letting"), ("boundary", "limits"),
            ("limitation", "period", "time"), ("sale", "sold"), ("writing", "written"))
LEASES, LEASES_AP = "UNION_1901_LEASES", "STATE_1960_GODOWNS"
LEASES_TG, ORDERS, PERIODS = "STATE_2016_GODOWNS", "UNION_1908_COURTS", "UNION_1930_PERIODS"
LONG = "Every letting shall state the hire. " * 120


class Meanings:
    def of(self, question):
        words = question.lower().replace(",", " ").replace(".", " ").split()
        row = np.array([[sum(word in same for word in words) for same in MEANINGS] + [0.01]], dtype="float32")
        return row / np.linalg.norm(row)


def _section(act, title, number, text, parts=()):
    whole = f"{act}_SECTION_{number}"
    rows = [(whole, None, text), *((f"{whole}_SUB_{at}", whole, part) for at, part in enumerate(parts, 1))]
    return [{"act": act, "number": number, "parent": parent, "id": name,
             "blob": {"chunk_id": name, "act_id": act, "section_number": number, "full_text": f"Listing 1 {title},  — s.{number}: Heading.\n{words}"}}
            for name, parent, words in rows]


def _judgment(case, name, court, year, paragraphs, citations=(), numbered=True):
    return [{"case": case, "id": f"{case}_P{at:04}", "blob": {
        "chunk_id": f"{case}_P{at:04}", "case_id": case, "case_name": name, "court": "As the store renamed it", "court_as_filed": court, "year": str(year),
        "own_citations": [{"text": text, "confirmed": sure} for text, sure in citations], "locator": place, "part": part, "parts": of,
        "numbering": "printed" if numbered else "none", "full_text": words}}
            for at, (place, part, of, words) in enumerate(paragraphs, 1)]


ACTS = {
    LEASES: ("The Leases Act, 1901", "in force", "india_code"),
    LEASES_AP: ("The Andhra Pradesh Godowns Act, 1960", "in force", "ours"),
    LEASES_TG: ("The Telangana Godowns Act, 1960", None, "ours"),
    ORDERS: ("The Courts Code, 1908", "not in force according to India Code", "ours"),
    PERIODS: ("The Periods Act, 1930", "in force", "india_code"),
}
PROVISIONS = [
    *_section(LEASES, "The Leases Act, 1901", "12", "12. Ending a lease.\n(1) A notice ending  a lease must be in writing.\n(2) It may be given by hand.",
              ["(1) A notice ending  a lease must be in writing.", "(2) It may be given by hand."]),
    *_section(LEASES, "The Leases Act, 1901", "12A", "12A. Hire.\nThe hire falls due on the first day."),
    *_section(LEASES, "The Leases Act, 1901", "13", f"13. What a letting says.\n{LONG}", ["(1) It names the boundary of the godown."]),
    *_section(LEASES_AP, "The Andhra Pradesh Godowns Act, 1960", "3", "3. A godown is let by the year."),
    *_section(LEASES_TG, "The Telangana Godowns Act, 1960", "3", "3. A godown is let by the year."),
    *_section(ORDERS, "The Courts Code, 1908", "Order_XXXIX_Rule_1", "1. An order may be made to keep things as they are."),
    *_section(PERIODS, "The Periods Act, 1930", "3", "3. A suit out of time is dismissed."),
    *_section(PERIODS, "The Periods Act, 1930", "Article_54", "54\nFor a sale.\nThree years"),
]
SC, HC = "Supreme Court of India", "High Court of Andhra Pradesh"
JUDGED = [
    ("Supreme Court", _judgment("SC_1999_RAMAYYA_VS_SITAMMA", "K. Ramayya vs Sitamma And Others", SC, 1999, [
        ("opening of the judgment", 1, 2, "JUDGMENT: Leave granted."), ("opening of the judgment", 2, 2, "The facts are short."),
        ("1", 1, 1, "1. The tenant was told by electronic\n\n   communication to leave."), ("2", 1, 2, "2. Counsel argued that it was not enough."),
        ("2", 2, 2, "We do not agree."), ("3", 1, 1, "3. The appeal is allowed.")], [("1999 AIR 1", False), ("(1999) 1 SCC 1", True)])),
    ("Telangana HC", _judgment("HC_2004_BALAYYA_VS_STATE", "Balayya vs State", HC, 2004, [
        ("passage 1", 1, 1, "The boundary was in dispute."), ("passage 2", 1, 1, "Section 12 of the Leases Act does not arise.")], numbered=False)),
    ("Telangana HC", _judgment("HC_2005_BALAYYA_VS_STATE", "Balayya vs State", HC, 2005, [("1", 1, 1, "1. This concerns the hire of a mill.")])),
]


def _store(folder, name, kind, rows, record, extra):
    place = folder / "legal_database" / "vector_store" / name
    place.mkdir(parents=True)
    db = sqlite3.connect(place / f"{name}.db")
    db.execute("create table chunks (doc_type text, pos integer, chunk_id text, act_id text, case_id text, parent_chunk_id text, section_number text, "
               "blob text, primary key (doc_type, pos))")
    db.executemany("insert into chunks values (?, ?, ?, ?, ?, ?, ?, ?)", [
        (kind, pos, row["id"], row.get("act"), row.get("case"), row.get("parent"), row.get("number"), json.dumps(row["blob"])) for pos, row in enumerate(rows)])
    extra(db, place)
    db.commit()
    db.close()
    words = bm25s.BM25()
    words.index([row["blob"]["full_text"].lower().split() for row in rows], show_progress=False)
    words.save(place / f"{name}_bm25s")
    index = faiss.IndexFlatIP(len(MEANINGS) + 1)
    index.add(np.concatenate([Meanings().of(row["blob"]["full_text"]) for row in rows]))
    faiss.write_index(index, str(place / f"{name}.index"))
    made = folder / ".nm" / "retrieval"
    made.mkdir(parents=True, exist_ok=True)
    (made / record).write_text(json.dumps({
        "doc_type": kind, "model": MODEL, "dimensions": index.d, "passages": len(rows), "passage_store": {"path": f"{name}/{name}.db"},
        "vector_index": {"path": f"{name}/{name}.index", "bytes": (place / f"{name}.index").stat().st_size},
        "bm25": {"path": f"{name}/{name}_bm25s", "params_sha256": hashlib.sha256((place / f"{name}_bm25s" / "params.index.json").read_bytes()).hexdigest()},
        "built_from": {"india_code": "legal_database\\raw_data\\IndiaCode\\2026-10-19"}}), encoding="utf-8")


def _the_acts(db, _):
    db.execute("create index idx_chunks_doc_act on chunks(doc_type, act_id, section_number)")
    db.execute("create table acts (act_id text primary key, record text)")
    db.executemany("insert into acts values (?, ?)", [(act, json.dumps({"title": title, "standing": standing, "source": source}))
                                                     for act, (title, standing, source) in ACTS.items()])


def _the_judgments(_, place):
    (place / "judgments.json").write_text(json.dumps([
        {"case_id": rows[0]["case"], "source_file": f"CaseLaws\\{court}\\{rows[0]['blob']['year']}\\{rows[0]['case']}.txt", "passages": len(rows)}
        for court, rows in JUDGED]), encoding="utf-8")


def make(folder):
    _store(folder, "acts_v5", "bare_act", PROVISIONS, "bare_acts.lineage.json", _the_acts)
    _store(folder, "judgments_v4", "case_law", [row for _, rows in JUDGED for row in rows], "judgments.lineage.json", _the_judgments)


class Reader:
    """A matter, and the library searched for it."""

    def __init__(self, place, meaning=None):
        self.store = matter_store.asked_by_card(standin.make())
        self.library = Library(self.store, place, meaning=meaning or Meanings())
        self.account = identifiers.new("user")
        self.matter = self.store.send(expected_revision=0, account=self.account, matter="new", words="Can my client be made to leave?",
                                      request=identifiers.new("request"))["matter"]

    def search(self, looking_for, **more):
        return self.library.search(account=self.account, matter=self.matter, looking_for=looking_for, **more)

    def read(self, **what):
        return self.library.read(account=self.account, matter=self.matter, **what)
