"""A small library, made for the tests in the shape of the real one, which no test reads (docs/03_design/part-10-authority-sources.md, section 7).
Every Act, judgment and party in it is invented.
"""
import hashlib
import json
import random
import sqlite3
import copy

import bm25s
import faiss
import numpy as np

from nm import matter_store
from nm.authority_sources import Library
from nm.authority_sources.meaning import MODEL
from nm.shared import identifiers
from standins import matter_store as standin

#: What the stand-in for the model of meanings knows: words that mean one thing.
_OF_ALL = (("notice", "intimation"), ("email", "electronic", "mail"), ("rent", "hire"), ("lease", "tenancy", "letting"), ("boundary", "limits"),
           ("limitation", "period", "time"), ("sale", "sold"), ("writing", "written"))
MEANINGS = (*_OF_ALL, ("overruled", "doubted", "larger"))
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
    """Each paragraph has its place, which part of it this is and of how many, and its words; and what it cites, where it cites anything."""
    return [{"case": case, "id": f"{case}_P{at:04}", "blob": {
        "chunk_id": f"{case}_P{at:04}", "case_id": case, "case_name": name, "court": "As the store renamed it", "court_as_filed": court, "year": str(year),
        "own_citations": [{"text": text, "confirmed": sure} for text, sure in citations], "locator": place, "part": part, "parts": of,
        "numbering": "printed" if numbered else "none", "full_text": words, **(cites[0] if cites else {})}}
            for at, (place, part, of, words, *cites) in enumerate(paragraphs, 1)]


def citing(*cases, acts=()):
    """What a paragraph cites, as the real library keeps it: judgments, held or not, and provisions, each with its Act's title in small letters."""
    return {"cited_cases": [{"citation": f"({1990 + at}) {at} SCC {at}", "case_ids": [case] if case else []} for at, case in enumerate(cases, 1)],
            "sections_cited": [{"act_as_written": act.title(), "keys": [act], "named": [], "reference": reference, "state": state, "through": None}
                               for act, reference, state in acts]}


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
TG, KA = "High Court for the State of Telangana", "High Court of Karnataka"
#: The three above, which stay where they are, and beside them judgments of the two High Courts since 2019, which answer one question differently, and one
#: of a third State's, on a point where all the others are silent.
OF_MORE_COURTS = [
    *JUDGED,
    ("Telangana HC", _judgment("TG_2021_NARSIMLU_VS_KISTAVVA", "Narsimlu vs Kistavva", TG, 2021, [
        ("1", 1, 1, "1. The tenant had a notice by email."),
        ("2", 1, 1, "2. A notice that is sent by email ends the lease.", citing("SC_1999_RAMAYYA_VS_SITAMMA", None, acts=[
            ("leases act 1901", "section 12", "held"), ("leases act 1901", "section 99", "held"), ("rent control act 1960", "section 3", "not_held")]))])),
    ("Andhra HC", _judgment("AP_2021_POLAYYA_VS_GANGAMMA", "Polayya vs Gangamma", HC, 2021, [
        ("1", 1, 1, "1. A notice that is sent by email does not end the lease.", citing("SC_1999_RAMAYYA_VS_SITAMMA", acts=[
            ("periods act 1930", "article 54", "held")]))])),
    ("Karnataka HC", _judgment("KA_2010_BASAVA_VS_MALLAMMA", "Basava vs Mallamma", KA, 2010, [
        ("1", 1, 1, "1. The keeper of a godown may hold back the goods until he is paid.", citing("KA_2010_BASAVA_VS_MALLAMMA"))])),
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
    bm25 = place / f"{name}_bm25s"
    file_hash = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    index_tree = [(item.relative_to(bm25).as_posix(), file_hash(item))
                  for item in sorted(bm25.rglob("*")) if item.is_file()]
    tree_hash = hashlib.sha256(json.dumps(index_tree, separators=(",", ":")).encode("utf-8")).hexdigest()
    case_proof = {"case_index_sha256": file_hash(place / "judgments.json")} if kind == "case_law" else {}
    (made / record).write_text(json.dumps({
        "doc_type": kind, "model": MODEL, "dimensions": index.d, "passages": len(rows),
        "passage_store": {"path": f"{name}/{name}.db", "sha256": file_hash(place / f"{name}.db")},
        "vector_index": {"path": f"{name}/{name}.index", "bytes": (place / f"{name}.index").stat().st_size,
                         "sha256": file_hash(place / f"{name}.index")},
        "bm25": {"path": f"{name}/{name}_bm25s", "params_sha256": file_hash(bm25 / "params.index.json"), "sha256": tree_hash},
        **case_proof,
        "built_from": {"india_code": "legal_database\\raw_data\\IndiaCode\\2026-10-19"}}), encoding="utf-8")


def _the_acts(db, _):
    db.execute("create index idx_chunks_doc_act on chunks(doc_type, act_id, section_number)")
    db.execute("create table acts (act_id text primary key, record text)")
    db.executemany("insert into acts values (?, ?)", [(act, json.dumps({"title": title, "standing": standing, "source": source}))
                                                     for act, (title, standing, source) in ACTS.items()])


def _the_judgments(_, place, selected=JUDGED):
    (place / "judgments.json").write_text(json.dumps([
        {"case_id": rows[0]["case"], "source_file": f"CaseLaws\\{court}\\{rows[0]['blob']['year']}\\{rows[0]['case']}.txt", "passages": len(rows)}
        for court, rows in selected]), encoding="utf-8")


#: Words that the searches know, by their meaning or by themselves, and some that say nothing of either.
KNOWN = [word for same in _OF_ALL for word in same] + ["godown", "mill", "tenant", "suit", "court", "held", "the", "of", "appeal", "section"]


def invented(how_many, *, folder="Supreme Court", court=SC, seed=1, first_year=1960, years=60, cites=()):
    """So many judgments of one court, each of a few paragraphs that are made of those words at random, and always the same for the same seed. Every
    third paragraph or so cites one or two judgments of `cites`."""
    chance, made = random.Random(seed), []
    for at in range(1, how_many + 1):
        paragraphs = [(str(number), 1, 1, f"{number}. " + " ".join(chance.choices(KNOWN, k=chance.randint(4, 30)))) for number in range(1, chance.randint(2, 7))]
        if cites:
            paragraphs = [(*one, *([citing(*chance.choices(cites, k=chance.randint(1, 2)))] if chance.random() < 0.35 else [])) for one in paragraphs]
        year = first_year + at % years
        made.append((folder, _judgment(f"{folder[:1]}{seed}_{year}_{at:03}", f"Party{at} vs Other{at}", court, year, paragraphs)))
    return made


def make(folder, *, revised=False, national_only=False, judged=None):
    """`judged`: other judgments, to be held in place of the three above."""
    provisions = copy.deepcopy(PROVISIONS)
    if revised:
        for row in provisions:
            row["blob"]["full_text"] = row["blob"]["full_text"].replace("must be in writing", "may be spoken, except for a disputed receipt")
    _store(folder, "acts_v5", "bare_act", provisions, "bare_acts.lineage.json", _the_acts)
    selected = [one for one in (JUDGED if judged is None else judged) if not national_only or one[0] == "Supreme Court"]
    _store(folder, "judgments_v4", "case_law", [row for _, rows in selected for row in rows], "judgments.lineage.json",
           lambda db, index: _the_judgments(db, index, selected))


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
