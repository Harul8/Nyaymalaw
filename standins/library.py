"""Authority sources' stand-in (docs/03_design/part-10-authority-sources.md, section 7): a few invented passages, given their labels by the
matter store as the real ones are. It finds whatever shares a word with what is looked for, and can be told that the library cannot be read.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from nm.authority_sources.cards import ACTS, BY_LINK, H19, H20, H21, H95, JUDGMENTS, each_thing
from nm.shared.failures import Failure
from nm.shared.web_discovery import refuse

VERSION = "library-stand-in"
PASSAGES = (
    {"kind": "P", "document": "LEASES_12", "points_to": "The Leases Act, 1901, section 12",
     "words": "12. Ending a lease.\n(1) A notice ending a lease must be in writing.\n(2) It may be given by hand, by post or by email."},
    {"kind": "P", "document": "PERIODS_54", "points_to": "The Periods Act, 1930, Article 54",
     "words": "54\nFor a suit on a sale of land.\nThree years from the date fixed for the sale."},
    {"kind": "J", "document": "RAMAYYA", "place": "17",
     "points_to": "K. Ramayya vs Sitamma And Others, (1999) 1 SCC 1 (Supreme Court of India, 1999), paragraph 17",
     "words": "17. We hold that a notice sent by email is a notice in writing. What was argued to the contrary has no substance."},
)


class LibraryStandIn:
    """`store` is the matter store as its cards give it. A passage can say in `cites` which documents it is about; what later courts said of a judgment
    is found by that alone."""

    def __init__(self, store: SimpleNamespace, *, unavailable: bool = False, passages=None, edition=VERSION):
        self._store, self.unavailable = store, unavailable
        self.edition=edition
        self._passages = PASSAGES if passages is None else passages
        self.asked: list[dict[str, Any]] = []
        self.search, self.read = H19.provides("search", self._search), H20.provides("read", self._read)
        self.later = H95.provides("later", self._later)
        self.web = H21.provides("web", refuse)

    def current_edition(self):
        return self.edition

    def _give(self, account: str, matter: str, passages: list[dict[str, Any]], **more: Any) -> list[dict[str, Any]]:
        kept = [{name: value for name, value in one.items() if name != "cites"} for one in passages]
        given = self._store.give_out(account=account, matter=matter, library=self.edition, passages=kept)["given"] if kept else []
        return [{**label, "points_to": one["points_to"], "version": "in force on 19 October 2026" if one["kind"] == "P" else None, **more}
                for one, label in zip(passages, given, strict=True)]

    def _heard(self, asked: dict[str, Any]) -> None:
        self.asked.append(asked)
        if self.unavailable:
            raise Failure("library.unavailable")

    def _search(self, *, account: str, matter: str, **asked: Any) -> dict[str, Any]:
        self._heard(asked)
        first, *more = [self._page(account, matter, **one) for one in each_thing(asked)]
        return {**first, "library": self.edition, **({"also": more} if more else {})}

    def _page(self, account: str, matter: str, **asked: Any) -> dict[str, Any]:
        words = {word.strip(".,?").lower() for word in asked["looking_for"].split() if len(word) > 3}
        found = [one for one in self._passages if any(word in one["words"].lower() for word in words)]
        given = {kind: self._give(account, matter, [one for one in found if one["kind"] == letter], whole=True) if asked.get("kind") in (None, kind) else []
                 for kind, letter in ((ACTS, "P"), (JUDGMENTS, "J"))}
        return {"acts": given[ACTS], "judgments": given[JUDGMENTS], "not_searched": []}

    def _read(self, *, account: str, matter: str, **asked: Any) -> dict[str, Any]:
        self._heard(asked)
        name = asked.get("act") or asked.get("judgment") or self._store.resolve(account=account, matter=matter, label=asked["label"])["points_to"]
        found = [one for one in self._passages if name.lower() in one["points_to"].lower()]
        whole = bool(asked.get("whole") and found and found[0]["kind"] == "J")
        if whole:
            found = [one for one in self._passages if one["document"] == found[0]["document"]]
        return {"passages": self._give(account, matter, found), "near": [] if found else [one["points_to"] for one in self._passages], "about": [],
                "library": self.edition, **({"title": found[0]["points_to"].rpartition(", ")[0], "part": 1, "parts": 1} if whole else {})}

    def _later(self, *, account: str, matter: str, **asked: Any) -> dict[str, Any]:
        self._heard(asked)
        name = asked.get("judgment") or self._store.resolve(account=account, matter=matter, label=asked["label"])["points_to"].rpartition(", ")[0]
        meant = next((one for one in self._passages if one["kind"] == "J" and name.lower() in one["points_to"].lower()), None)
        if meant is None:
            return {"passages": [], "near": [one["points_to"] for one in self._passages if one["kind"] == "J"], "about": [], "not_searched": [], "library": self.edition}
        found = [one for one in self._passages if meant["document"] in one.get("cites", ())]
        given = self._give(account, matter, found, whole=True, by=BY_LINK, latest=False)
        return {"judgment": meant["points_to"].rpartition(", ")[0], "cited_by": len({one["document"] for one in found}), "since": 1999, "near": [], "about": [],
                **({"cited_last": 2026} if found else {}), "found": {"passages": len(found), "judgments": len({one["document"] for one in found})}, "passages": given,
                "looked_through": [{"court": "Supreme Court of India", "first": 1999, "last": 2026}], "not_searched": [], "library": self.edition}
