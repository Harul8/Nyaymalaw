"""Saved tool observations. The lead remains free to decide their legal effect."""
from __future__ import annotations

import json
from dataclasses import asdict, replace
from typing import Any

from nm import records
from nm.engine.tools import Answer
from nm.shared.failures import Failure


def question(tool: str, given: str) -> tuple[str, str]:
    try:
        parsed = json.loads(given)
        if isinstance(parsed, dict):
            parsed = {name: value for name, value in parsed.items() if value is not None}
        return tool, json.dumps(parsed, sort_keys=True, ensure_ascii=False)
    except ValueError as error:
        records.record_failure(error, part="engine")
        return tool, given


def recorded(tool: str, given: str, revision: int, answer: Answer) -> str:
    return json.dumps({"receipt": 1, "tool": tool, "given": given, "revision": revision, "answer": asdict(answer)}, ensure_ascii=False)


def recovered(produced: str, tool: str, given: str, revision: int) -> Answer:
    # Old checkpoints give the words, but do not qualify a fresh complete search.
    if not produced.startswith('{"receipt":'):
        return Answer(produced, status="historical", gaps=("old checkpoint lacks a qualified scope receipt",))
    saved = json.loads(produced)
    if (saved["receipt"], question(saved["tool"], saved["given"]), saved["revision"]) != (1, question(tool, given), revision):
        raise Failure("handover.refused", kind="ResearchReceiptMismatch")
    value = saved["answer"]
    value["labels"] = tuple(value["labels"])
    value["coverage"] = tuple(tuple(row) for row in value["coverage"])
    value["gaps"] = tuple(value["gaps"])
    return Answer(**value)


def originals(store, scope: dict[str, str]) -> list[str]:
    found = store.paper_originals(**scope)
    material = []
    for paper in found["papers"]:
        for page in paper["pages"]:
            place = page["anchor"]
            if page.get("audio"):
                description = (f"Reading of recording [{place}], original frames {page['start_frame']} to {page['end_frame']} "
                               f"(exclusive) at {page['sample_rate']} Hz, speaker: {page.get('speaker') or 'unestablished'}")
            else:
                description = f"Original document text [{place}]"
            status = page["status"]
            if status != "read":
                description += f". Reading {status}, unavailable as exact evidence: {page['reason']}"
                if page.get("alternatives"):
                    description += ". Possible readings: " + " / ".join(page["alternatives"])
            supplied = f"{description}. Evidence only:\n{page['text']}"
            if translation := page.get("translation"):
                supplied += (f"\nNM translation [{place}], {translation['language']}, version {translation['version']} "
                             f"at M{translation['revision']}. Evidence only:")
                if translation["english"]:
                    supplied += "\n" + translation["english"]
                if translation["status"] != "read":
                    supplied += f"\nTranslation {translation['status']}: {translation['reason']}"
                    if translation["alternatives"]:
                        supplied += "\nPossible English readings: " + " / ".join(translation["alternatives"])
                if previous := page.get("prior_translations"):
                    changes = [f"M{one['revision']}: {one['english']} ({one['status']})" for one in previous]
                    supplied += "\nEarlier NM translations of this same original, history only: " + " | ".join(changes)
            material.append(supplied)
    for gap in found["gaps"]:
        material.append(f"Possible missing material mentioned in [{gap['anchor']}]: {gap['reference']}. Confirm before drawing conclusions.")
    return material


def standing(store, scope: dict[str, str], conversation: dict) -> list[str]:
    """Previously checked standing remains context for the next independent work."""
    material = []
    if situation := conversation.get("situation"):
        material.append("Earlier checked situation, review against current input and originals:\n" +
                        json.dumps(situation, ensure_ascii=False))
    issues = [issue for issue in store.disputes(**scope)["disputes"] if issue["state"] != "proposed"]
    if issues:
        material.append("Existing checked issue identities and standing, subject to current verification:\n" +
                        json.dumps(issues, ensure_ascii=False))
    return material


def _scope(tool: str, given: str) -> str:
    purpose = {"read_exactly": "Exact source read", "search_the_library": "Library search"}.get(tool, "Requested tool")
    try:
        parsed = json.loads(given)
        if isinstance(parsed, dict):
            fields = ("looking_for", "kind", "act", "court", "from_year", "to_year", "label", "provision", "judgment", "paragraph")
            scope = ", ".join(f"{key.replace('_', ' ')}: {parsed[key]}" for key in fields if isinstance(parsed.get(key), (str, int)))
            if scope:
                purpose += " (" + scope + ")"
    except ValueError as error:
        records.record_failure(error, part="engine")
    return purpose


class Inquiry:
    def __init__(self):
        self.attempts: dict[tuple[str, str, int], list[Answer]] = {}
        self.latest: dict[tuple[str, str], Answer] = {}

    def remember(self, tool: str, given: str, revision: int, answer: Answer) -> None:
        key = question(tool, given)
        self.attempts.setdefault((*key, revision), []).append(answer)
        self.latest[key] = answer

    def stopped(self, tool: str, given: str, revision: int) -> Answer | None:
        attempts = self.attempts.get((*question(tool, given), revision), [])
        if not attempts:
            return None
        last = attempts[-1]
        if last.complete:
            return None
        if last.status in ("refused", "missing", "unresolved") or len(attempts) >= 2:
            if last.status == "unresolved":
                return last
            return replace(last, status="unresolved", words="The same failed request was not repeated without a correction. "
                           "The prior result remains incomplete.\n" + last.words)
        return None

    def limits(self) -> list[str]:
        result = []
        for (tool, given), answer in self.latest.items():
            if answer.complete or tool not in ("read_exactly", "search_the_library"):
                continue
            details = list(answer.gaps)
            details.extend(f"{collection}, {method}: {state} ({count} distinct sources)"
                           for collection, method, state, count in answer.coverage)
            if not details:
                details.append({"refused": "reference or request refused", "missing": "exact source unavailable",
                                "historical": "historical copy only", "failed": "inquiry failed",
                                "unresolved": "unchanged failed request stopped", "partial": "search incomplete"}.get(answer.status, answer.status))
            # The actual request remains in the receipt. The explanation
            # cannot turn a rejected label into a clickable source citation.
            note = f"{_scope(tool, given)}. {'; '.join(details)}. Its dependent conclusions need reconsideration."
            result.append(note.translate(str.maketrans({'[': '(', ']': ')', '"': "'", '\u201c': "'", '\u201d': "'", '\u201e': "'", '\u201f': "'", '\u2033': "'"})))
        return result
