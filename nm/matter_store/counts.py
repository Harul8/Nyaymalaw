"""What NM counts by itself: the days left to each last day, the date of the law's text, and how often each of its own checks objected: H94
(docs/01_requirements.md, Appendix C, CR-19). With them stands which courts NM searched for a reply (CR-27), and what it looked for and did not find, as
the lead itself says (CR-20).

What stands below a reply is worked out once, on the day that the reply is made, and is kept beside it, since an entry never changes. The figures of
the checks belong to no matter and to no account, and hold no word of any."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import timedelta
from typing import Any

from nm.matter_store.cards import CHECKS, H94
from nm.matter_store.shared import Answer, Shared
from nm.shared import clock
from nm.shared.cards import day_given
from nm.shared.failures import Failure
from nm.shared.labels import cited_in, left_out, named_in
from nm.shared.projection import in_words
from nm.shared.wording import writes

#: What is kept beside an entry of NM's, by its kind: the days that were left, what the library says of the date of its law, which courts its
#: judgments were looked for in, what was looked for and not found, and the lines that it rests on, where the advocate had it before any independent
#: reading.
DAYS, LAW, COURTS, MISSED, ITS_LINES = "days left", "law as of", "courts searched", "not found", "lines"
#: The library names a provision by its Act first, and an Act by its name and year.
_ACT = re.compile(r"(.*?, \d{4})(?=,|$)")
JUDGMENTS = "Judgments"
#: Where the library says how a judgment without numbers is to be cited, that is for the lead, and no date.
_HOW_TO_CITE = re.compile(r"\s*Cite by [^.]*\.")
#: What the name of a check has after it in the figures, where it was not certain.
_IN_DOUBT = ", in doubt"


class Counts(Shared):
    def _count_commands(self) -> None:
        self.check_figures = self._provide(H94, "check_figures", self._check_figures)

    # ------------------------------------------------------------------------------------------------------- beside a reply ---

    def _keep_beside(self, db: sqlite3.Connection, matter: str, number: int, kind: str, item: Any) -> None:
        db.execute("INSERT INTO beside_entry VALUES (?,?,?,?)",
                   (matter, number, kind, self._lock(json.dumps(item, ensure_ascii=False), matter, "beside entry", number, kind)))

    def _counted_beside(self, db: sqlite3.Connection, matter: str, number: int) -> dict[str, Any]:
        """What stands below an entry of NM's, as it was when that was made. Nothing, for one from before CR-19."""
        kept = {one["kind"]: one["item"] for one in db.execute("SELECT kind,item FROM beside_entry WHERE matter=? AND entry=?", (matter, number))}
        return {field: json.loads(self._unlock(kept[kind], matter, "beside entry", number, kind))
                for field, kind in (("days_left", DAYS), ("law_as_of", LAW), ("courts", COURTS), ("not_found", MISSED)) if kind in kept}

    def _keep_its_lines(self, db: sqlite3.Connection, matter: str, number: int, words: str, lines: list[dict[str, str]]) -> None:
        """CR-40: those of these lines whose source the entry cites, for the independent reader who comes to it."""
        cited = {label for one in cited_in(words) for label in one.labels}
        if its := [{name: one[name] for name in ("source", "text")} for one in lines if cited.intersection(named_in(one["source"]))]:
            self._keep_beside(db, matter, number, ITS_LINES, its)

    def _lines_beside(self, db: sqlite3.Connection, matter: str) -> dict[int, list[dict[str, str]]]:
        return {one["entry"]: json.loads(self._unlock(one["item"], matter, "beside entry", one["entry"], ITS_LINES))
                for one in db.execute("SELECT entry,item FROM beside_entry WHERE matter=? AND kind=?", (matter, ITS_LINES))}

    def _count_days_left(self, db: sqlite3.Connection, account: str, matter: str, number: int, words: str) -> None:
        """FR-17: how many days were left, when a reply was made, to each last day that it gives: one that it puts on the board, or that NM has there
        and that it names in the words in which the board shows that day. Code reads no date out of what a reply says (CR-40). One that no longer
        holds is none of them. Where the day given is no day, there is nothing to count."""
        made = clock.read(db.execute("SELECT at FROM entry WHERE matter=? AND number=?", (matter, number)).fetchone()["at"]).date()

        def gives(day: str) -> bool:
            return (last := day_given(day)) is not None and writes({"words": words}, in_words(last))
        given = [(one["day"], one["purpose"]) for days, reply, _ in self._days_that_hold(db, matter, self._issues_on_board(db, account, matter))
                 for one in days if reply == number or gives(one["day"])]
        named = {day for day, _ in given}
        given += [(day, purpose) for day, purpose in self._days_put(db, matter) if day not in named and gives(day)]
        left = [{"day": day, "purpose": left_out(purpose), "left": (last - made) // timedelta(days=1)}
                for day, purpose in sorted(dict.fromkeys(given)) if (last := day_given(day))]
        if left:
            self._keep_beside(db, matter, number, DAYS, {"on": made.isoformat(), "last_days": left})

    def _date_the_law(self, db: sqlite3.Connection, matter: str, number: int, law: list[dict] | None) -> None:
        """FR-41: what the library says of the date of the text of each Act, and of its judgments, that a reply rests on. A place of which it says
        another thing than of the rest is named by itself."""
        said = {one["label"]: _HOW_TO_CITE.sub("", one.get("version") or "").strip() or None for one in law or []}
        places = [(said.get(label), found["points_to"], JUDGMENTS if label.startswith("J") else
                   act[1] if (act := _ACT.match(found["points_to"])) else found["points_to"].rpartition(", ")[0] or found["points_to"])
                  for label, found in self._rests_on(db, matter, number) if label[0] in "PJ"]
        together: dict[str | None, list[str]] = {}
        for version, place, whole in places:
            name = whole if len({one for one, _, other in places if other == whole}) == 1 else place
            if name not in together.setdefault(version, []):
                together[version].append(name)
        if together:
            self._keep_beside(db, matter, number, LAW, [{"named": names, **({"version": version} if version else {})} for version, names in together.items()])

    def _name_courts(self, db: sqlite3.Connection, matter: str, number: int, courts: list[str] | None) -> None:
        """FR-14, FR-123: where the judgments behind a reply were looked for. Nothing, where NM looked for none."""
        if courts:
            self._keep_beside(db, matter, number, COURTS, courts)

    def _name_what_was_missed(self, db: sqlite3.Connection, matter: str, number: int, projection: dict | None) -> None:
        """FR-14, FR-122: what the lead says that it looked for and did not find. Code says it of nothing by itself."""
        if missed := (projection or {}).get("not_found"):
            self._keep_beside(db, matter, number, MISSED, [{"what": left_out(one["what"]).strip() or one["what"], "tried": one["tried"]} for one in missed])

    def _missed_before(self, db: sqlite3.Connection, matter: str, turn: str) -> list[dict[str, Any]]:
        """What the replies of earlier turns said of that, each thing once, as the latest of them has it."""
        found: dict[str, dict[str, Any]] = {}
        for row in db.execute("SELECT b.entry,b.item FROM beside_entry b JOIN entry e ON e.matter=b.matter AND e.number=b.entry "
                              "WHERE b.matter=? AND b.kind=? AND e.turn<>? ORDER BY b.entry", (matter, MISSED, turn)):
            for one in json.loads(self._unlock(row["item"], matter, "beside entry", row["entry"], MISSED)):
                found[" ".join(one["what"].casefold().split())] = {"entry": f"M{row['entry']}", **one}
        return list(found.values())

    # ---------------------------------------------------------------------------------------------------- how its own checks did ---

    def _count_checks(self, db: sqlite3.Connection, figures: list[dict] | None) -> None:
        """Adds to the figures of today. They are kept with the reply, in one transaction, so that no objection is counted twice."""
        today = clock.today().isoformat()
        for one in sorted(figures or [], key=lambda one: (one["check"], one["certain"], one["outcome"])):
            db.execute("INSERT INTO check_figure VALUES (?,?,?,?) ON CONFLICT (day,named,outcome) DO UPDATE SET times=check_figure.times+excluded.times",
                       (today, one["check"] + ("" if one["certain"] else _IN_DOUBT), one["outcome"], one["times"]))

    def _check_figures(self, *, proof: str, owner_view: str) -> Answer:
        authority = self._owner_feedback(proof, owner_view)
        with self._database.reading() as db:
            since = db.execute("SELECT min(day) AS day FROM check_figure").fetchone()["day"]
            rows = db.execute("SELECT named,outcome,sum(times) AS times FROM check_figure GROUP BY named,outcome").fetchall()
        if self._owner_feedback(proof, owner_view) != authority:
            raise Failure("access.not_yours")
        found = [{"check": one["named"].removesuffix(_IN_DOUBT), "certain": not one["named"].endswith(_IN_DOUBT), "outcome": one["outcome"],
                  "times": int(one["times"])} for one in rows]
        return {**({"since": since} if since else {}),
                "figures": sorted(found, key=lambda one: (CHECKS.index(one["check"]), not one["certain"], one["outcome"]))}
