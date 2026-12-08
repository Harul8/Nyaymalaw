"""The held law as the new engine's model asks for it (plan AN.82, piece 82b; D450-D456, 8 Dec 2026).

The model asks for law in its own words: a search in plain words (within the Acts it names, where it names them), a provision by
its Act and number, or a judgment found earlier read whole. This module fetches it from the held library only - never from any
other store and never from a model - and gives it back as labelled passages: P for a provision, J for a judgment's passage or a
whole judgment. Each passage keeps the exact held words it was given with and where they came from, so that code can later check
every citation, quotation and name against what the model was actually given (piece 82c).

Nothing here judges relevance, meaning or which law governs: that is the model's work, on the passages it reads. Code only fetches,
labels and keeps the record. Where the held law cannot be reached at all the turn gives no legal answer (D454 (1)): LawUnavailable.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from nm.core_engine.retrieval import SearchUnavailable, in_force, offered
from nm.shared.citation_contracts import provision_label, statute_title


class LawUnavailable(RuntimeError):
    """The held law could not be reached, so no point of law can be grounded (D454 (1))."""


@dataclass(frozen=True)
class Passage:
    """One labelled passage of held law, exactly as it was given to the model."""

    label: str
    kind: str
    title: str
    locator: str
    text: str
    #: Where its words came from in the library: corpus revision, the stored positions and chunk identities, the Act's or the
    #: judgment's own identity. Code checks against this; the model never sees it.
    source: dict = field(repr=False)
    note: str = ""

    def block(self) -> str:
        head = f"[{self.label}] {self.title}, {self.locator}" if self.locator else f"[{self.label}] {self.title}"
        return head + (f"\n({self.note})" if self.note else "") + "\n" + self.text


def _judgment_title(row):
    parts = [str(row.get("case_name") or row.get("case_id") or "").strip()]
    court, year, citation = (str(row.get(name) or "").strip() for name in ("court", "year", "citation"))
    parts += [value for value in (court, year) if value]
    title = ", ".join(part for part in parts if part)
    return f"{title} ({citation})" if citation else title


def _provision_title(row):
    return statute_title(str(row.get("act_name") or row.get("act_id") or ""), str(row.get("act_id") or ""))


def _standing_note(row):
    # The store's mark on a provision of an Act India Code does not list as in force (P21). No mark is no finding either way.
    mark = in_force(row)
    return f"Marked in the library: {mark}" if mark else ""


class Library:
    """The passages given to the model in one turn, and the means to fetch more.

    search: the held-law search (nm.core_engine.retrieval.SearchPort). passages: every passage given, by label, in the order
    given. A passage already given is never given twice under a new label: the same held words keep their first label."""

    def __init__(self, search, *, results=None):
        self.search = search
        self.results = results
        self.passages: dict[str, Passage] = {}
        self._labels: dict[tuple, str] = {}
        self._cases: dict[str, str] = {}
        self._queries = 0

    # ------------------------------------------------------------------ what the model may ask for

    def find(self, question, acts=()):
        """A search in the model's own words, within the Acts it names where it names them. Returns (passages, notes)."""
        record = self._search(question, list(dict.fromkeys(a.strip() for a in acts if a.strip())) or None)
        given = [self._give(candidate) for candidate in record["candidates"]]
        notes = self._issues(record, f'the search "{question}"')
        unheld = [entry["name"] for entry in record.get("instruments", ()) if not entry.get("candidates")]
        if unheld:
            notes.append(f'No Act we hold is named {", ".join(repr(name) for name in unheld)}; the search "{question}" '
                         "was made across the library instead.")
        referred = self._referred(record, given)
        if referred:
            notes.append("The provisions given refer to " + "; ".join(referred) + ". Ask for any of them by its Act and number "
                         "if you need it.")
        if not given:
            notes.append(f'The search "{question}" found nothing in the library.')
        return self._unique(given), notes

    def section(self, act, number):
        """A provision by its Act and number, read from the held Act that name is. Returns (passages, notes)."""
        record = self._search(f"{act} {number}", None, named=[{"act": act, "section": number}])
        entry = next(iter(record.get("named", ())), None)
        notes = self._issues(record, f"{number} of {act}")
        if entry is None:
            return [], notes + [f"{number} of {act} could not be read."]
        by_id = {candidate["id"]: candidate for candidate in offered(record)}
        given = [self._give(by_id[identity]) for identity in entry["found"] if identity in by_id]
        if entry["state"] == "not_held":
            notes.append(f"{number} of {act}: not in the library ({entry['reason']}).")
        elif entry["state"] == "unavailable":
            notes.append(f"{number} of {act} could not be read just now ({entry['reason']}).")
        elif entry["state"] == "ambiguous":
            notes.append(f"{number} of {act} may be more than one held provision; each is given. {entry['reason']}".strip())
        return self._unique(given), notes

    def judgment(self, label):
        """The whole of a judgment a passage given earlier comes from, read from the library in its stored order."""
        given = self.passages.get(label)
        case_id = self._cases.get(label)
        if given is None or given.kind != "judgment" or not case_id:
            return [], [f"{label} is not a judgment passage given in this matter, so there is nothing to read whole."]
        key = ("whole", case_id)
        if key in self._labels:
            return [self.passages[self._labels[key]]], []
        try:
            read = self.search.read_judgment(case_id)
        except SearchUnavailable as exc:
            raise LawUnavailable("The held judgments could not be read") from exc
        paragraphs = read.get("paragraphs") or []
        if not paragraphs:
            return [], [f"The judgment of {label} could not be read whole; its passages given stand."]
        rows = [row for _, row in paragraphs]
        words = "\n\n".join(self._paragraph(row) for row in rows)
        passage = self._add(key, "judgment", _judgment_title(rows[0]), "the whole judgment", words, {
            "corpus_revision": read.get("corpus_revision"), "case_id": case_id,
            "positions": [position for position, _ in paragraphs],
            "chunk_ids": [row.get("chunk_id") for row in rows]}, case_id=case_id)
        return [passage], []

    # ------------------------------------------------------------------ fetching

    def _search(self, text, instruments, named=None):
        self._queries += 1
        query = [{"query_id": f"q{self._queries}", "text": text}]
        try:
            return self.search.search(query, instruments, results=self.results,
                                      **({"named": named} if named is not None else {}))
        except SearchUnavailable as exc:
            raise LawUnavailable("The held law could not be searched") from exc

    @staticmethod
    def _issues(record, what):
        if record.get("state") == "ready" or not record.get("issues"):
            return []
        return [f"Part of {what} could not be completed in the library, so it may have missed something held."]

    def _referred(self, record, given):
        shown = {passage.label for passage in given}
        names = []
        for candidate in record.get("connected", ()):
            row = candidate["source"]
            key = self._key(candidate)
            if key in self._labels and self._labels[key] in shown:
                continue
            name = provision_label(_provision_title(row), str(row.get("section_number") or ""))
            if name not in names:
                names.append(name)
        return names

    # ------------------------------------------------------------------ labelling

    @staticmethod
    def _key(candidate):
        segments = candidate.get("context", {}).get("segments") or []
        positions = tuple(segment["position"] for segment in segments) or (candidate["position"],)
        return (candidate["kind"], candidate["corpus_revision"], positions)

    @staticmethod
    def _paragraph(row):
        locator = str(row.get("locator") or row.get("paragraph_num") or "").strip()
        words = row["full_text"].strip()
        return f"{locator}. {words}" if locator and not words.startswith(locator) else words

    def _give(self, candidate):
        key = self._key(candidate)
        if key in self._labels:
            return self.passages[self._labels[key]]
        row = candidate["source"]
        segments = candidate.get("context", {}).get("segments") or [{"position": candidate["position"], "row": row}]
        rows = [segment["row"] for segment in segments]
        if candidate["kind"] == "provision":
            title = _provision_title(row)
            number = str(row.get("section_number") or "")
            locator = provision_label("", number).strip(" ,") if number else ""
            # The held words already carry the provision's heading; they are given exactly as held.
            text = "\n".join(each["full_text"].strip() for each in rows)
            note, case_id = _standing_note(row), None
        else:
            title = _judgment_title(row)
            locator = "paragraphs " + ", ".join(str(each.get("locator") or each.get("paragraph_num") or "?") for each in rows) \
                if len(rows) > 1 else f"paragraph {row.get('locator') or row.get('paragraph_num') or '?'}"
            text = "\n\n".join(self._paragraph(each) for each in rows)
            note, case_id = "", row.get("case_id")
        return self._add(key, candidate["kind"], title, locator, text, {
            "corpus_revision": candidate["corpus_revision"], "candidate_id": candidate["id"],
            "positions": [segment["position"] for segment in segments],
            "chunk_ids": [each.get("chunk_id") for each in rows],
            "act_id": row.get("act_id"), "case_id": row.get("case_id")}, note=note, case_id=case_id)

    def _add(self, key, kind, title, locator, text, source, *, note="", case_id=None):
        prefix = "P" if kind == "provision" else "J"
        label = f"{prefix}{1 + sum(1 for each in self.passages if each.startswith(prefix))}"
        passage = Passage(label, kind, title, locator, text, source, note)
        self.passages[label] = passage
        self._labels[key] = label
        if case_id:
            self._cases[label] = case_id
        return passage

    @staticmethod
    def _unique(passages):
        seen, out = set(), []
        for passage in passages:
            if passage.label not in seen:
                seen.add(passage.label)
                out.append(passage)
        return out
