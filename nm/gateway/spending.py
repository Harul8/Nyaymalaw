"""The owner's local live route: the switch that lets this computer's NM call the real model, and what each matter may spend.

The switch is a file of settings in NM's data folder, written only by the owner (python -m nm.installation --live-local). Without it NM
calls no real model. With it, every call is first held against its matter's allowance at its most possible cost:

- a call starts only while the matter has spent less than its allowance, and only if its most possible cost still fits under the hard
  stop (the allowance and the overrun the owner allowed);
- an answer settles the call at what it actually cost;
- a call that reached the provider but whose answer was lost keeps its whole held amount, and the matter calls nothing more until the
  owner settles it by hand (python -m nm.installation --settle-unknown). The provider gives no way to look up one call's price.

This is the owner's own test route for invented matters. The qualified paid route of the build plan (5H) is a separate thing.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from nm.gateway.models import Model
from nm.shared import clock, database, identifiers
from nm.shared.failures import Failure

SETTING = "live-local.json"
LEDGER = "live-spending.db"
#: The most a model may write in one answer on this route, its thinking included. It bounds what one call can cost.
OUTPUT_TOKENS = 32_000
#: One millionth of a US dollar, the unit the models' prices are worked out in.
MILLIONTHS = Decimal(1_000_000)

SHAPE = database.Shape("live spending", 1, """CREATE TABLE calls (
    attempt TEXT PRIMARY KEY, matter TEXT NOT NULL, account TEXT NOT NULL, step TEXT NOT NULL, model TEXT NOT NULL,
    held INTEGER NOT NULL CHECK (held >= 0), cost INTEGER, at TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('held', 'answered', 'refused', 'unknown', 'reconciled'))) STRICT;""")


@dataclass(frozen=True)
class Limits:
    """In millionths of a US dollar, for each matter."""
    allowance: int
    hard_stop: int
    output_tokens: int
    papers: bool


def limits(folder: Path) -> Limits | None:
    """The owner's switch, or None where there is none. A damaged one refuses every call rather than guess."""
    place = folder / SETTING
    if not place.exists():
        return None
    try:
        given = json.loads(place.read_text(encoding="utf-8"))
        found = Limits(given["allowance"], given["hard_stop"], given["output_tokens"], given["papers"])
    except (OSError, ValueError, KeyError, TypeError):
        raise Failure("gateway.not_allowed", kind="LiveSettingDamaged") from None
    if (any(type(value) is not int for value in (found.allowance, found.hard_stop, found.output_tokens)) or type(found.papers) is not bool
            or not 0 < found.allowance <= found.hard_stop <= 10 * MILLIONTHS or not 1000 <= found.output_tokens <= 128_000):
        raise Failure("gateway.not_allowed", kind="LiveSettingDamaged")
    return found


def turn_on(folder: Path, allowance_usd: str, overrun_percent: str, *, papers: bool = True) -> Limits:
    try:
        allowance, overrun = Decimal(allowance_usd), Decimal(overrun_percent)
    except InvalidOperation:
        raise ValueError("the allowance is dollars, such as 1, and the overrun a percentage, such as 10") from None
    if not (Decimal("0.01") <= allowance <= 10 and 0 <= overrun <= 100):
        raise ValueError("the allowance is between $0.01 and $10 a matter, and the overrun between 0 and 100 per cent")
    hard_stop = allowance * (1 + overrun / 100)
    chosen = Limits(int(allowance * MILLIONTHS), int(hard_stop * MILLIONTHS), OUTPUT_TOKENS, papers)
    if hard_stop > 10:
        raise ValueError("the allowance and its overrun come to more than $10 a matter")
    if not (folder / LEDGER).exists():
        database.create(folder / LEDGER, SHAPE)
    (folder / SETTING).write_text(json.dumps(chosen.__dict__, indent=2), encoding="utf-8")
    return chosen


def most_possible(model: Model, body: bytes, output_tokens: int) -> int:
    """No call is sent more tokens than it has bytes, nor writes more than its limit: the most it can cost, in millionths."""
    return model.cost(tokens_in=len(body), tokens_out=output_tokens, ready=0, kept=0)


class Spending:
    """The record of what each matter's calls hold and cost, in a file of its own beside NM's stores."""

    def __init__(self, folder: Path, given: Limits):
        # The file is made with the owner's switch. Without it NM does not start, rather than call with nothing held.
        self._db, self.limits = database.Database(folder / LEDGER, SHAPE), given
        self._writing = self._db.writing

    @staticmethod
    def used(db, matter: str) -> int:
        return db.execute("SELECT coalesce(sum(CASE WHEN state IN ('held', 'unknown') THEN held ELSE cost END), 0) FROM calls "
                          "WHERE matter = ?", (matter,)).fetchone()[0]

    def hold(self, *, matter: str, account: str, step: str, model: str, most: int) -> str:
        """Holds the most the call can cost, or refuses it. Nothing is sent without a hold."""
        with self._writing() as db:
            if db.execute("SELECT 1 FROM calls WHERE matter = ? AND state = 'unknown'", (matter,)).fetchone():
                raise Failure("access.allowance_used", kind="CostNotKnownHeld")
            used = self.used(db, matter)
            if used >= self.limits.allowance or used + most > self.limits.hard_stop:
                raise Failure("access.allowance_used", kind="MatterLimit")
            attempt = identifiers.new("sending")
            db.execute("INSERT INTO calls VALUES (?, ?, ?, ?, ?, ?, NULL, ?, 'held')",
                       (attempt, matter, account, step, model, most, clock.written(clock.now())))
        return attempt

    def settle(self, attempt: str, cost: int, *, answered: bool) -> None:
        """What the call actually cost: nothing, where the provider refused the work or it never reached the provider."""
        with self._writing() as db:
            db.execute("UPDATE calls SET state = ?, cost = ? WHERE attempt = ? AND state = 'held'",
                       ("answered" if answered else "refused", cost, attempt))

    def answered(self, *, account: str, matter: str, step: str) -> bool:
        """Whether this step's model call was answered on this route, and so may be relied on where its words are released."""
        with self._writing() as db:
            return db.execute("SELECT 1 FROM calls WHERE account = ? AND matter = ? AND step = ? AND state = 'answered'",
                              (account, matter, step)).fetchone() is not None

    def lost(self, attempt: str) -> None:
        """The call reached the provider and its answer was lost: its whole hold stays, and its matter stops."""
        with self._writing() as db:
            db.execute("UPDATE calls SET state = 'unknown' WHERE attempt = ? AND state = 'held'", (attempt,))

    def reconcile(self, attempt: str, cost: int) -> dict:
        """The owner's figure for a lost call, read from the provider's own usage page."""
        if type(cost) is not int or cost < 0:
            raise ValueError("the cost is a number of dollars, zero or more")
        with self._writing() as db:
            row = db.execute("SELECT * FROM calls WHERE attempt = ?", (attempt,)).fetchone()
            if row is None or row["state"] != "unknown":
                raise ValueError("there is no lost call with that number")
            db.execute("UPDATE calls SET state = 'reconciled', cost = ? WHERE attempt = ?", (cost, attempt))
            return {"matter": row["matter"], "used": self.used(db, row["matter"])}

    def report(self) -> list[dict]:
        with self._writing() as db:
            matters = [row[0] for row in db.execute("SELECT DISTINCT matter FROM calls ORDER BY matter")]
            return [{"matter": matter, "used": self.used(db, matter),
                     "calls": db.execute("SELECT count(*) FROM calls WHERE matter = ?", (matter,)).fetchone()[0],
                     "lost": [row[0] for row in db.execute("SELECT attempt FROM calls WHERE matter = ? AND state = 'unknown'", (matter,))]}
                    for matter in matters]
