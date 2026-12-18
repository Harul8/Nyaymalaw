"""What each card of the front door does, and what stands before it: who is asking, and whether a change came from NM's own page
(docs/03_design/part-02-front-door.md, sections 2.1, 3.2 and 3.3). The addresses are in addresses.py."""
from __future__ import annotations

import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from nm.front_door.accounts import Accounts, new_secret
from nm.front_door.cards import H1, H2, H5, H65, PAPER_COMMANDS
from nm.front_door.email_access import EmailAccess
from nm.front_door.words import told
from nm.gateway.cards import H33
from nm.shared import identifiers, labels
from nm.shared.failures import Failure


@dataclass(frozen=True)
class Parts:
    """What the front door works with. The program that starts it puts these together."""
    #: The matter store, as its cards give it.
    store: SimpleNamespace
    accounts: Accounts
    #: H33, which says who a person is.
    who_is: Callable[..., dict[str, Any]]
    #: For each provider that can be used, the address of its sign-in page, given the check value.
    #: Asked for each time, because the owner may give NM its registration while it runs.
    sign_in_pages: Callable[[], Mapping[str, Callable[[str], str]]]
    #: NM's own addresses, such as https://nyaymalaw.in. A change is taken only from a page of one of these.
    own_addresses: frozenset[str]
    email_access: Callable[[], EmailAccess | None] = lambda: None
    # Only a separately authorised synthetic evaluator can use this provisional paper route.
    paper_evaluator: Callable[[str], bool] = lambda _: False


class Door:
    def __init__(self, parts: Parts):
        self._parts, self._who_is = parts, H33.uses("who_is", parts.who_is)
        self.start = H1.provides("start", self._start)
        self.return_ = H1.provides("return", self._return)
        self.sign_out = H1.provides("sign_out", self._sign_out)
        self.send = H2.provides("send", self._send)
        self.follow = H5.provides("follow", self._follow)
        self.paper_evaluator = parts.paper_evaluator

    def paper(self, action: str, account: str, fields: dict[str, Any]) -> dict[str, Any]:
        if not self.paper_evaluator(account) or action not in (*PAPER_COMMANDS, "paper_pages"):
            raise Failure("access.not_yours")
        card = H65 if action == "paper_pages" else H2
        receiver = card.provides(action, getattr(self._parts.store, action))
        return card.uses(action, receiver)(account=account, **fields)

    # ---------------------------------------------------------------------------------------------------- what stands before all ---

    def ways_in(self) -> list[str]:
        return list(self._parts.sign_in_pages())

    def email_access(self) -> EmailAccess | None:
        return self._parts.email_access()

    def sign_in_value(self, browser: str) -> str:
        return self._parts.accounts.page_value(browser)

    def who(self, session: str | None) -> str:
        """The account whose session this is. Nothing else in a request says who is asking."""
        account = self._parts.accounts.who(session)
        if account is None:
            raise Failure("access.not_signed_in")
        return account

    def for_the_page(self, session: str, account: str) -> dict[str, str | bool]:
        """The value the page sends with every change, and a mark by which it sees that someone else has signed in."""
        return {"page_value": self._parts.accounts.page_value(session), "person": self._parts.accounts.person(account),
                "contact_unconfirmed": self._parts.accounts.contact_unconfirmed(account)}

    def from_our_page(self, session: str, origin: str | None, value: str | None) -> None:
        """A change is taken only from NM's own page. The browser says where a change comes from, and the page sends a value that only it
        can read. Each covers what the other misses."""
        if origin not in self._parts.own_addresses:
            raise Failure("access.other_site", kind="OtherOrigin")
        if not secrets.compare_digest((value or "").encode(), self._parts.accounts.page_value(session).encode()):
            raise Failure("access.other_site", kind="NoPageValue")

    # ------------------------------------------------------------------------------------------------------------- H1, sign in ---

    def _start(self, *, provider: str) -> dict[str, Any]:
        pages = self._parts.sign_in_pages()
        if provider not in pages:
            raise Failure("access.signin_failed", kind="NotSetUp")
        check = new_secret()
        return {"check": check, "page": pages[provider](check)}

    def _return(self, *, provider: str, code: str, check: str, kept: str) -> dict[str, Any]:
        if not secrets.compare_digest(check, kept):
            raise Failure("access.signin_failed", kind="CheckValue")
        try:
            person = self._who_is(provider=provider, code=code, check=check, request=identifiers.new("request"))
        except Failure as refused:
            if refused.code == "gateway.provider_refused":
                raise Failure("access.signin_failed", kind="ProviderRefused") from refused
            raise
        return {"session": self._parts.accounts.enter(provider, person["number"], person["email"], confirmed=person["confirmed"])}

    def _sign_out(self, *, session: str) -> dict[str, Any]:
        self._parts.accounts.leave(session)
        return {}

    # ----------------------------------------------------------------------------------------- H2, H5 and H7, work on a matter ---

    def _send(self, *, account: str, matter: str, words: str, request: str, expected_revision: int,
              answers: int | None = None) -> dict[str, Any]:
        sent = self._parts.store.send(account=account, matter=matter, words=words, request=request,
                                      expected_revision=expected_revision, answers=f"M{answers}" if answers is not None else None)
        return {"matter": sent["matter"], "number": _place(sent["entry"]), "request": request, "ahead": sent["ahead"]}

    def matters(self, account: str) -> dict[str, Any]:
        """H7, the list."""
        return self._parts.store.list(account=account)

    def _follow(self, *, account: str, matter: str, after: int = 0, wait: int = 0) -> dict[str, Any]:
        found = self._parts.store.open(account=account, matter=matter, after=after, wait=wait)
        return {
            "name": found["name"], "last": found["last"], "revision": found["revision"], "progress": found["progress"], "state": found["turn"], "ahead": found["ahead"],
            "told": told(found["code"]) if found.get("code") else None,
            "entries": [{"number": _place(one["label"]), "whose": one["whose"], "words": _without_labels(one["words"], one["cites"]), "at": one["at"],
                         "sources": [_to_its_reader(source["called"]) for source in one["cites"]],
                         "answers": _place(one["answers"]) if one.get("answers") else None} for one in found["entries"]],
        }

    def passage(self, account: str, matter: str, number: int, source: int) -> dict[str, Any]:
        """H7, the source behind a citation."""
        found = self._parts.store.passage(account=account, matter=matter, entry=f"M{number}", source=source)
        return found | {"called": _to_its_reader(found["called"])}


#: Two characters that stand for nothing in any writing. Between them is the number of the source that a reply cites there.
_OPENS, _CLOSES = "\ue000", "\ue001"


def _without_labels(words: str, cites: list[dict[str, str]]) -> str:
    place = {one["label"]: at for at, one in enumerate(cites, 1)}
    words = words.replace(_OPENS, " ").replace(_CLOSES, " ")
    for one in reversed(list(labels.cited_in(words)) if cites else []):
        words = words[:one.start] + "".join(f"{_OPENS}{place[label]}{_CLOSES}" for label in one.cites if label in place) + words[one.end:]
    return words


def _to_its_reader(called: str) -> str:
    return called.replace("the advocate's", "your")


def _place(label: str) -> int:
    """A message's place in the conversation. The page is never sent a label."""
    return labels.read(label).number
