"""What each card of the front door does, and what stands before it: who is asking, and whether a change came from NM's own page
(docs/03_design/part-02-front-door.md, sections 2.1, 3.2 and 3.3). The addresses are in addresses.py."""
from __future__ import annotations

import json
import hashlib
import secrets
import threading
from collections.abc import Callable, Mapping
from contextlib import contextmanager, nullcontext
from functools import partial
from dataclasses import dataclass, replace
from types import SimpleNamespace
from typing import Any

from nm.front_door.accounts import Accounts
from nm.front_door.cards import H1, H2, H5, H41, H51, H53, H56, H65, H85, PAPER_COMMANDS
from nm.front_door.allowance_cards import H52
from nm.front_door.email_access import EmailAccess
from nm.front_door.registration import CAUTION
from nm.front_door.private_access import Guard
from nm.front_door.words import told
from nm.export import Export, H9
from nm.gateway.cards import H33
from nm.owner_console import Console, H58, H59
from nm.matter_store.cards import H8, H13, H48, H66,H67,H88
from nm.paper_reader import limits
from nm.turn_runner.cards import H6, H69
from nm.shared.cards import fingerprint
from nm.shared import clock, identifiers, labels
from nm.front_door.security import state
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
    #: The owner's live route reads every advocate's papers for real (21 December 2026): the page then speaks of papers, not an exercise.
    papers_live: bool = False
    #: CR-31: what that route's reader takes, for the page to show and to keep to. All that NM can take, where nobody says less.
    paper_limits: Mapping[str, Any] | None = None
    # Only a named, older unit-level synthetic fixture may explicitly disable
    # the new presentation gate. Normal application entry is protected.
    protected_private: bool = True
    # Set only by an explicitly qualified local installation or isolated test.
    export_converter: str | None = None
    export_temp: str | None = None
    standing_edition: Callable[[], str | None] | None = None
    public_processor: Callable[[], str | None] | None = None


class Door:
    def __init__(self, parts: Parts):
        self._parts, self._who_is = parts, H33.uses("who_is", parts.who_is)
        self._commands = threading.RLock()
        self.private = parts.accounts.private
        self.protected_private = parts.protected_private
        if parts.accounts.positions is not None:
            parts.accounts.security.reconcile_pending(self._ways_available())
        self.start = H1.provides("start", self._start)
        self.return_ = H1.provides("return", self._return)
        self.sign_out = H1.provides("sign_out", self._sign_out)
        self.register = H51.provides("settle", self._settle)
        self.security_request = H56.provides("request", self._security_request)
        self._console = Console(parts.accounts, parts.store)
        self._owner_panel = H58.uses("panel",self._console.panel)
        self.feedback_source = H8.uses("feedback_source",parts.store.feedback_source)
        self.feedback_preview = H2.provides("feedback_preview", H8.uses("feedback_preview",parts.store.feedback_preview))
        self.feedback_commit = H2.provides("feedback_commit", H8.uses("feedback_commit",parts.store.feedback_commit))
        self._owner_adjust = H59.uses("adjust", self._console.adjust)
        self._owner_settings = H59.uses("settings", self._console.change_settings)
        self._balance = H52.uses("balance", parts.accounts.allowance.read)

        self.closure_prepare = H41.provides("prepare", self._closure_prepare)
        self.closure_cancel = H41.provides("cancel", self._closure_cancel)
        self.closure_confirm = H41.provides("confirm", self._closure_confirm)
        self.closure_status = H41.provides("status", self._closure_status)
        self.delete_prepare = H85.provides("prepare", self._delete_prepare)
        self.delete_confirm = H85.provides("confirm", self._delete_confirm)
        self.delete_cancel = H85.provides("cancel", self._delete_cancel)
        self.delete_status = H85.provides("status", self._delete_status)
        self.delete_pending = H85.provides("pending", self._delete_pending)
        self.send = H2.provides("send", self._send)
        self.export_file = H2.provides("export", self._export_file)
        self.acknowledge = H2.provides("acknowledge", self._acknowledge)
        self.correct_paper = H2.provides("correct_paper", self._correct_paper)
        self._control_turn = H6.uses("control", H6.provides("control", H48.uses("control_in_view", parts.store.control_in_view)))
        self._compare_on_open=H69.uses("compare_on_open",H69.provides("compare_on_open",parts.store.plan_standing)) if hasattr(parts.store,"plan_standing") else None
        self.control = H2.provides("control", self._apply_control)
        self.follow = H5.provides("follow", self._follow)
        self.folder_list = H5.provides("folder_list", parts.store.folder_list)
        self.folder_read = H5.provides("folder_read", parts.store.folder_read)
        self.folder_save = H2.provides("folder_save", parts.store.folder_save)
        self.folder_remove = H2.provides("folder_remove", parts.store.folder_remove)
        self.present = H65.provides("open", self._present)
        self.matters = H65.provides("list", self._matters)
        self.passage = H65.provides("passage", self._passage)
        self.paper_evaluator = parts.paper_evaluator
        self.papers_live, self.paper_limits = parts.papers_live, parts.paper_limits or limits()

    @contextmanager
    def command(self, session: str, account: str):
        # Revocation and local admission linearize here. Keep external calls
        # outside this gate. P5 independently compares the current scope in
        # the transaction that makes the effect.
        with self._commands:
            if self.who(session) != account:
                raise Failure("access.not_signed_in")
            yield

    def view_fields(self, session: str, fields: dict[str, Any]) -> dict[str, Any]:
        if type(fields.get("version")) is not int or fields["version"] != H2.version:
            raise Failure("handover.refused")
        if "browser" in fields or fingerprint().problem(fields.get("view")):
            raise Failure("handover.refused")
        browser = self._parts.accounts.page_value(session)
        return {name: value for name, value in fields.items() if name != "version"} | {"browser": browser}

    def check_view(self, account: str, fields: dict[str, Any]) -> None:
        current = self._parts.store.view_current(account=account, browser=fields["browser"])
        if (current.get("view"), current.get("matter")) != (fields.get("view"), fields.get("matter")):
            raise Failure("access.not_yours")

    def view_current(self, session: str, account: str, expected: str | None = None, position: bool = False) -> dict[str, Any]:
        browser = self._parts.accounts.page_value(session)
        current = self._parts.store.view_current(account=account, browser=browser)
        found = self._parts.store.list_position(account=account) if position else {}
        if expected and current["view"] == expected and current["matter"] != "new":
            self.verify_read(session, dict(account=account, matter=current["matter"], browser=browser, view=expected))
        elif position and self.who(session) != account:
            raise Failure("access.not_signed_in")
        return {"view": current["view"], **found}

    def _standing_edition(self):
        return self._parts.standing_edition() if self._parts.standing_edition else None

    def view_open(self, session: str, account: str, fields: dict[str, Any]) -> dict[str, Any]:
        if type(fields.get("version")) is not int or fields["version"] != H2.version or set(fields) != {"version", "matter", "operation", "previous"}:
            raise Failure("handover.refused")
        opened=self._parts.store.view_open(account=account,browser=self._parts.accounts.page_value(session),
                                           **{name:value for name,value in fields.items() if name!="version"})
        edition=self._standing_edition()
        if self._compare_on_open and edition and fields["matter"]!="new":
            self.allows(account,"reading")
            self._compare_on_open(account=account,matter=fields["matter"],edition=edition,epoch=self.private.faults.assess())
        return opened

    def paper(self, action: str, account: str, fields: dict[str, Any]) -> dict[str, Any]:
        if not self.paper_evaluator(account) or action not in (*PAPER_COMMANDS, "paper_pages"):
            raise Failure("access.not_yours")
        card = H65 if action == "paper_pages" else H53 if action == "paper_dictate" else H2
        receiver = card.provides(action, getattr(self._parts.store, "paper_pages_in_view" if action == "paper_pages" else action))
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

    def for_the_page(self, session: str, account: str) -> dict[str, Any]:
        """The value the page sends with every change, a mark by which it sees that someone else has signed in, and where the account
        stands: registering, or active with the notices it has still to accept (S24)."""
        standing = self._parts.accounts.registration.standing(account)
        result = {"page_value": self._parts.accounts.page_value(session), "person": self._parts.accounts.person(account),
                  "contact_unconfirmed": self._parts.accounts.contact_unconfirmed(account), "account": standing, "caution_text": CAUTION}
        result["closure_enabled"] = self._parts.accounts.positions is not None and hasattr(self._parts.store, "freeze_account")
        if self._parts.accounts.restricted(session):
            return result | {"restricted": True, "account": self.restricted_profile(standing)}
        if self._parts.accounts.positions is not None:
            try:
                if self.private.faults.read()["faults"]:
                    result["fault_notices"]=True
            except Failure as held:
                records.record_failure(held,part="front door",step="H88 fault_entry")
        result["deletion_enabled"] = self._parts.accounts.positions is not None and hasattr(self._parts.store, "delete_prepare")
        if self._parts.accounts.is_owner(session):
            result["owner"] = True
        return result

    @staticmethod
    def restricted_profile(standing: dict[str, Any]) -> dict[str, Any]:
        return {**standing, "notices": [], "needs": []}

    def restricted(self, session: str) -> bool:
        return self._parts.accounts.restricted(session)

    def balance(self, account: str) -> dict[str, Any]:
        """With the live route on (DR-044), also the percentage of the account's dollars left: in this one answer, not a second request."""
        self.allows(account, "reading")
        found, dollars = self._balance(account=account), self._parts.accounts.dollars
        return found if dollars is None else found | {"dollars_left": dollars.standing(account)["left"]}

    def confirm_feedback(self, session, account, matter, fields):
        with self.command(session,account):
            self.allows(account,"new")
            self.verify_read(session,dict(account=account,matter=matter,browser=fields["browser"],view=fields["view"]))
            return self.feedback_commit(account=account,matter=matter,**fields)

    def owner_panel(self, session: str, context: str, document: str, name: str):
        proof = self._parts.accounts.owner_proof(session)
        view = self.private.owner_view(self.private.member(context,document,session))
        found = self._owner_panel(proof=proof,panel=name,owner_view=view)
        return {"panel":found["panel"],"data": json.loads(found["payload"])}

    def fault_owner_change(self,session,context,document,action,fields):
        proof=self._parts.accounts.owner_proof(session)
        view=self.private.owner_view(self.private.member(context,document,session))
        return self._console.fault_change(proof,view,action,fields)

    def fault_owner_status(self,session,context,document,fault,contacts=False,cursor=None):
        proof=self._parts.accounts.owner_proof(session)
        view=self.private.owner_view(self.private.member(context,document,session))
        return self._console.fault_status(proof,view,fault,contacts,cursor)

    def _fault_recipient(self,member,candidate=None):
        found=H88.uses("fault_entry",self._parts.store.fault_entry)(account=member.account,member=self.private.fault_member(member),candidate=candidate)
        return found | {"notices":json.loads(found["notices"])}

    def fault_notices(self,session,context,document):
        member=self.private.member(context,document,session)
        found=self._fault_recipient(member)
        return found | {"member":self.private.fault_member(member)}

    def fault_acknowledge(self,session,context,document,fields):
        member=self.private.member(context,document,session)
        with self.private.faults.exclusion(),self.private.exclusion(member.account):
            return H67.uses("fault_ack",self._parts.store.fault_ack)(
                account=member.account,member=self.private.fault_member(member),**fields)

    def fault_correct(self,session,context,document,fields):
        member=self.private.member(context,document,session)
        self.allows(member.account,"new")
        edition=self._standing_edition()
        if not edition:
            raise Failure("library.unavailable")
        with self.private.faults.exclusion(),self.private.exclusion(member.account):
            return H66.uses("fault_correct",self._parts.store.fault_correct)(account=member.account,
                member=self.private.fault_member(member),edition=edition,**fields)

    def owner_feedback(self, session: str, context: str, document: str, feedback: str):
        proof = self._parts.accounts.owner_proof(session)
        view = self.private.owner_view(self.private.member(context,document,session))
        return self._console.feedback(proof,view,feedback)

    def owner_overview(self, session: str, context: str, document: str) -> dict[str, Any]:
        proof = self._parts.accounts.owner_proof(session)
        view = self.private.owner_view(self.private.member(context,document,session))
        return self._console.overview(proof,view)

    def owner_operations(self, session: str, context: str, document: str) -> dict[str, Any]:
        proof = self._parts.accounts.owner_proof(session)
        view = self.private.owner_view(self.private.member(context,document,session))
        return self._console.operations(proof,view)

    def owner_adjust(self, session: str, account: str, context: str, document: str, fields: dict[str, Any]) -> dict[str, Any]:
        with self.command(session, account):
            proof = self._parts.accounts.owner_proof(session)
            view = self.private.owner_view(self.private.member(context,document,session))
            return self._owner_adjust(proof=proof,owner_view=view,**fields)

    def owner_dollars(self, session: str, account: str, context: str, document: str, fields: dict[str, Any]) -> dict[str, Any]:
        """DR-044: a dollar grant from the console."""
        with self.command(session, account):
            proof = self._parts.accounts.owner_proof(session)
            view = self.private.owner_view(self.private.member(context,document,session))
            return self._console.grant_dollars(proof=proof,owner_view=view,**fields)

    def owner_recheck(self, session: str, password: str, network: str) -> dict[str, Any]:
        """DR-044: the owner's password again, before console changes."""
        return {"until": self._parts.accounts.recheck_owner_password(session, password, network)}

    def owner_settings(self, session: str, account: str, context: str, document: str, fields: dict[str, Any]) -> dict[str, Any]:
        with self.command(session, account):
            proof = self._parts.accounts.owner_proof(session)
            view = self.private.owner_view(self.private.member(context,document,session))
            return self._owner_settings(proof=proof,owner_view=view,**fields)

    def allows(self, account: str, need: str) -> None:
        """Checked again on every request: what the account may do now, given where it stands."""
        self._parts.accounts.registration.allows(account, need)

    def notice(self, name: str, revision: int) -> str:
        """Public dated notice text is independent of the visitor's account."""
        return self._parts.accounts.registration.notice(name, revision)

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
        check = self._parts.accounts.new_check()
        return {"check": check, "page": pages[provider](check)}

    def _return(self, *, provider: str, code: str, check: str, kept: str) -> dict[str, Any]:
        if not kept or not secrets.compare_digest(check.encode(), kept.encode()):
            raise Failure("access.signin_failed", kind="CheckValue")
        self._parts.accounts.claim_check(check)
        try:
            person = self._who_is(provider=provider, code=code, check=check, request=identifiers.new("request"))
        except Failure as refused:
            if refused.code == "gateway.provider_refused":
                raise Failure("access.signin_failed", kind="ProviderRefused") from refused
            raise
        return {"session": self._parts.accounts.enter(provider, person["number"], person["email"], confirmed=person["confirmed"],
                                                      issuer=person["issuer"], check=check, claimed=True)}

    def security_overview(self, account: str, session: str) -> dict[str, Any]:
        found = self._parts.accounts.security.overview(account, session)
        if found.get("restricted"):
            return found | {"providers": [way for way in self.ways_in() if way in found["proof_methods"]],
                            "password_available": "password" in found["proof_methods"]}
        return found | {"providers": self.ways_in(), "password_available": self.email_access() is not None}

    def _security_request(self, *, account: str, session: str, **given) -> dict[str, Any]:
        with self.command(session, account):
            if given["action"] == "link" and given["fields"].get("provider") not in self.ways_in():
                raise Failure("access.signin_failed")
            if given["action"] == "add_password" and self.email_access() is None:
                raise Failure("access.not_yours")
            result = self._parts.accounts.security.request(account, session, **given, available=self._ways_available())
        return self._security_page(result)

    def _ways_available(self) -> tuple[str, ...]:
        return tuple(self.ways_in()) + (("password",) if self.email_access() is not None else ())

    def _security_page(self, result: dict[str, Any]) -> dict[str, Any]:
        if "check" in result:
            pages = self._parts.sign_in_pages()
            if result["provider"] not in pages:
                raise Failure("access.signin_failed")
            return result | {"page": pages[result["provider"]](result["check"])}
        return result

    def security_return(self, session: str, provider: str, check: str, kept: str, code: str) -> dict[str, Any]:
        if not kept or not secrets.compare_digest(check, kept) or provider not in self.ways_in():
            raise Failure("access.signin_failed")
        service = self._parts.accounts.security
        service.claim(session, provider, check)
        person = self._who_is(provider=provider, code=code, check=check, request=identifiers.new("request"))
        account = self.who(session)
        with self.command(session, account):
            result = service.finish(session, provider, check, person, self._ways_available())
        return self.confirm_fresh_proof(account, session, self._security_page(result))

    def _settle(self, *, account: str, operation: str, action: str, fields: dict[str, Any]) -> dict[str, Any]:
        if self.protected_private and action == "edit":
            with self.private.exclusion(account), self.private.lock:
                self.private.prepare_declaration(account, operation, fields)
                result = self._parts.accounts.registration.settle(account, operation=operation, action=action, fields=fields)
                self.private.finish_declaration(account, operation)
                return result
        return self._parts.accounts.registration.settle(account, operation=operation, action=action, fields=fields)

    def _deletion_authority(self, session: str, account: str) -> str:
        if self._parts.accounts.positions is None or self.who(session) != account:
            raise Failure("access.not_yours")
        self.allows(account, "reading")
        return self._parts.accounts.page_value(session)

    def _delete_prepare(self, *, account: str, session: str, operation: str, matter: str, revision: int, view: str) -> dict[str, Any]:
        with self.private.exclusion(account):
            browser = self._deletion_authority(session, account)
            prepared = self._parts.store.delete_prepare(account=account, matter=matter, operation=operation,
                                                    revision=revision, browser=browser, view=view)
            if prepared["phase"] != "prepared":
                return prepared
            accounts = self._parts.accounts
            def remember(db):
                session_mark = accounts._mark(session)
                old = db.execute("SELECT * FROM deletion_selection WHERE operation=?", (operation,)).fetchone()
                if old and (old["account"], old["session"], old["matter"], old["revision"], old["view"]) != (account, session_mark, matter, revision, view):
                    raise Failure("access.not_yours")
                if old is None:
                    db.execute("INSERT INTO deletion_selection VALUES (?,?,?,?,?,?,?,?,?,NULL)",
                               (operation, account, session_mark, matter, revision, view, prepared["challenge"], state(db, account)["revision"], prepared["expires"]))
            accounts._database.write(remember)
            if self.protected_private:
                try:
                    self.private.require_feedback_drained(account,matter)
                except Failure as held:
                    if held.kind != "PrivateDrainPending":
                        raise
                    return prepared | {"feedback_pending":True}
            return prepared

    def _delete_confirm(self, *, account: str, session: str, operation: str, challenge: str, proof: str, permitted=None) -> dict[str, Any]:
        with self.private.exclusion(account):
            if self.protected_private:
                self.private.require_drained(account, permitted)
                with self._parts.accounts._database.reading() as db:
                    selected = db.execute("SELECT matter FROM deletion_selection WHERE operation=? AND account=?",(operation,account)).fetchone()
                if selected:
                    self.private.require_feedback_drained(account,selected["matter"])
            return self._delete_effect(account=account, session=session, operation=operation, challenge=challenge, proof=proof)

    def confirm_private_deletion(self, permitted, **fields):
        return H85.provides("confirm", partial(self._delete_confirm, permitted=permitted))(**fields)

    def _delete_effect(self, *, account: str, session: str, operation: str, challenge: str, proof: str) -> dict[str, Any]:
        browser = self._deletion_authority(session, account)
        accounts = self._parts.accounts
        def authorize(db):
            row = db.execute("SELECT * FROM deletion_selection WHERE operation=?", (operation,)).fetchone()
            if row is None or (row["account"], row["session"], row["challenge"]) != (account, accounts._mark(session), challenge):
                raise Failure("access.not_yours")
            if row["authorized_proof"] == proof:
                return
            if row["authorized_proof"] or clock.read(row["expires"]) <= clock.now():
                raise Failure("access.signin_failed")
            accounts.security.consume_close_proof(db, account, session, proof, row["expected"],
                                                 binding={"target": operation,"challenge": challenge}, kind="delete_proof")
            db.execute("UPDATE deletion_selection SET authorized_proof=? WHERE operation=?", (proof,operation))
        accounts._database.write(authorize)
        found = self._parts.store.delete_confirm(account=account, operation=operation, browser=browser, challenge=challenge)
        self._dispose_deletion(account, operation)
        return found

    def _delete_cancel(self, *, account: str, session: str, operation: str, challenge: str) -> dict[str, Any]:
        browser = self._deletion_authority(session, account)
        found = self._parts.store.delete_cancel(account=account, operation=operation, browser=browser, challenge=challenge)
        if found["phase"] == "cancelled":
            accounts = self._parts.accounts
            with accounts._database.reading() as db:
                selected = db.execute("SELECT matter FROM deletion_selection WHERE operation=? AND account=? AND session=? AND challenge=?",
                                      (operation, account, accounts._mark(session), challenge)).fetchone()
            if selected:
                return found | {"matter": selected["matter"]}
        return found

    def _delete_status(self, *, account: str, session: str, operation: str) -> dict[str, Any]:
        self._deletion_authority(session, account)
        found = self._parts.store.delete_status(account=account, operation=operation)
        self._dispose_deletion(account, operation)
        return found

    def _dispose_deletion(self, account, operation):
        positions = self._parts.accounts.positions
        if positions is None:
            return
        receipt = positions.replay(operation)
        if receipt and receipt.payload.get("kind") == "matter" and receipt.payload.get("account") == account:
            self.private.reconcile_matter(receipt)

    def _delete_pending(self, *, account: str, session: str) -> dict[str, Any]:
        browser = self._deletion_authority(session, account)
        return self._parts.store.delete_pending(account=account, browser=browser)

    def confirm_fresh_proof(self, account, session, receipt, permitted=None):
        binding = receipt.get("binding")
        if not binding:
            return receipt
        fields = {"account": account, "session": session, "operation": binding["target"],
                  "challenge": binding["challenge"], "proof": receipt["proof"]}
        if receipt["proof_kind"] == "delete_proof":
            with self.command(session, account):
                return {"deletion": self.confirm_private_deletion(permitted, **fields)}
        if receipt["proof_kind"] == "close_proof":
            return {"closure": H41.provides("confirm", partial(self._closure_confirm, permitted=permitted))(**fields)}
        raise Failure("access.not_yours")

    def _closure_prepare(self, *, account, session, operation):
        with self.command(session,account),self.private.exclusion(account):
            found=self._parts.accounts.closure.prepare(account,session,operation)
            if self.protected_private and found["phase"]=="prepared":
                try:
                    self.private.require_feedback_drained(account)
                except Failure as held:
                    if held.kind != "PrivateDrainPending":
                        raise
                    return found | {"feedback_pending":True}
            return found

    def _closure_cancel(self, *, account, session, operation, challenge):
        with self.command(session, account):
            return self._parts.accounts.closure.cancel(account, session, operation, challenge)

    def _closure_confirm(self, *, account, session, operation, challenge, proof, permitted=None):
        with self.command(session, account), self.private.exclusion(account):
            if self.protected_private:
                self.private.require_drained(account, permitted)
                self.private.require_feedback_drained(account)
            frozen = self._parts.accounts.closure.freeze(account, session, operation, challenge, proof)
        return self._finish_closure(account, operation, frozen)

    def _finish_closure(self, account, operation, frozen):
        result = self._parts.accounts.closure.resume(account, operation, self._parts.store) if frozen["phase"] == "frozen" else frozen
        if result.get("deadline") and clock.read(result["deadline"]) <= clock.now():
            raise Failure("access.not_yours")
        return result

    def _closure_status(self, *, operation, token):
        account, status = self._parts.accounts.closure.lookup(operation, token)
        return self._finish_closure(account, operation, status)

    def private_guard(self, context: str, document: str, session: str, matter_issue: bool,
                      matter: str | None = None, declaration_required: bool = False, owner_kind: str | None = None,
                      folder_issue: bool = False, export_issue: bool = False,
                      feedback: str | None = None, owner_panel: str | None = None,
                      fault_notice=False,candidate=None) -> Guard:
        member = self.private.member(context, document, session)
        view = position = owner_authority = None
        if owner_kind:
            if self.restricted(session):
                raise Failure("access.suspended")
            if member.confirmation:
                raise Failure("access.not_yours", kind="NotOwner")
            proof = self._parts.accounts.owner_proof(session)
            owner_authority = self._parts.accounts.owner_authority(proof, fresh=owner_kind == "fresh")
        if matter_issue:
            if self.restricted(session):
                raise Failure("access.suspended")
            # Registration is still checked at the owning boundary. A refusal
            # supplies no private response and preserves the existing semantics.
            self.allows(member.account, "reading")
            browser = self._parts.accounts.page_value(session)
            try:
                if folder_issue:
                    position = self._parts.store.folder_position(account=member.account)["position"]
                else:
                    current = self._parts.store.view_current(account=member.account, browser=browser)
                    view = current["view"]
                    if matter:
                        if current["matter"] != matter or not view:
                            raise Failure("access.not_yours")
                        self.verify_read(session, {"account": member.account, "matter": matter, "browser": browser, "view": view})
                    position = self._parts.store.list_position(account=member.account)["position"]
                    if export_issue:
                        folder = self._parts.store.folder_position(account=member.account)["position"]
                        edition=self._standing_edition()
                        position = hashlib.sha256(f"{position}/{folder}/{edition}".encode("utf-8")).hexdigest()
            except Failure as error:
                if error.code == "access.not_yours":
                    raise Failure(error.code, kind="PrivateScopeNotFound") from error
                if error.code == "store.busy":
                    raise Failure(error.code, kind="PrivateScopeUnavailable") from error
                raise
        guard = self.private.guard(context, document, session, matter=matter, view=view, position=position,
                                  matter_issue=matter_issue, declaration_required=declaration_required, owner_kind=owner_kind,
                                  owner_authority=owner_authority, folder_issue=folder_issue, export_issue=export_issue)
        if fault_notice or matter_issue:
            if fault_notice and not matter_issue and self.restricted(session):
                raise Failure("access.suspended")
            if fault_notice or guard.fault_active:
                found=self._fault_recipient(member,candidate)
                if not fault_notice:
                    if not found["allowed"]:
                        raise Failure("store.busy",kind="FaultPosition")
                    if matter and any(one["matter"]==matter and not one["seen"] for one in found["notices"]):
                        raise Failure("store.busy",kind="FaultAcknowledgement")
                guard=replace(guard,fault=found["epoch"],fault_member=self.private.fault_member(member),
                              fault_position=found["position"],fault_presentation=found["presentation"],fault_notice=fault_notice)
        if feedback or owner_panel:
            if not owner_kind:
                raise Failure("access.not_yours")
            owner_view = self.private.owner_view(member)
            if feedback:
                found = H13.uses("feedback_guard",self._parts.store.feedback_guard)(proof=proof,owner_view=owner_view,feedback=feedback)
                guard = replace(guard,feedback=feedback,feedback_parent=found["parent"],feedback_account=found["recipient"],
                                position=found["position"],owner_view=owner_view)
            elif owner_panel == "feedback":
                found = H13.uses("feedback_list",self._parts.store.feedback_list)(proof=proof,owner_view=owner_view)
                guard = replace(guard,position=found["position"],owner_view=owner_view,owner_panel=owner_panel)
            else:
                guard = replace(guard,owner_view=owner_view,owner_panel=owner_panel)
        return guard

    def _issue_scope(self, delivery: str, guard: Guard, session: str) -> dict[str, Any]:
        if guard.feedback:
            return {"delivery":delivery,"account":guard.member.account,"guard":guard.digest,"matter":guard.feedback_parent,
                    "feedback":guard.feedback,"proof":self._parts.accounts.owner_proof(session),"owner_view":guard.owner_view}
        return {"delivery": delivery, "account": guard.member.account, "guard": guard.digest, "matter": guard.matter,
                "browser": self._parts.accounts.page_value(session) if guard.matter else None, "view": guard.view}

    def prepare_issue(self, delivery: str, guard: Guard, session: str, body: bytes, matter_issue: bool,
                      manifest: dict[str, Any], content_issue: bool) -> None:
        digest = self.private.prepare_issue(guard, body, matter_issue, delivery, manifest, content_issue)
        if content_issue:
            self._parts.store.issue_prepare(**self._issue_scope(delivery, guard, session), digest=digest,
                                            rendition=json.dumps(manifest, sort_keys=True, separators=(",", ":")), caution=guard.caution)

    def consume_issue(self, delivery: str, guard: Guard, session: str, content_issue: bool) -> None:
        if content_issue:
            self._parts.store.issue_consume(**self._issue_scope(delivery, guard, session))
        self.private.consume(delivery, guard)

    def cancel_unsent_issue(self, delivery: str, guard: Guard, session: str) -> None:
        """The actual transport proved the prepared issue never began consumption."""
        self._parts.store.issue_unsent(**self._issue_scope(delivery, guard, session))
        self.private.mark_unsent(delivery, guard)

    def presentation(self, delivery: str, context: str, document: str, session: str, confirm: bool) -> dict[str, Any]:
        member = self.private.member(context, document, session)
        owner = self.private.owner_grant(delivery)
        saved = self.private.positions.read("private-issue/"+delivery) if self.private.positions else None
        parent = saved.payload.get("feedback_account") if saved else None
        with (self.private.owner_exclusion() if owner else nullcontext()),self.private.faults.exclusion(), self.private.feedback_exclusion(member.account,parent), self.private.lock:
            member = self.private.member(context, document, session)
            row, protected = self.private.issue(delivery, member)
            if bool(protected.get("owner_kind")) != owner:
                raise Failure("access.not_yours")
            if confirm:
                # A late receipt confirms only the original exposed issue. It
                # neither reopens the parent nor authorises new presentation.
                self.private.acknowledge(delivery, member, protected)
                if row["content_issue"]:
                    self._parts.store.issue_confirm(delivery=delivery, account=member.account, guard=row["guard"],
                                                    matter=protected["matter"], view=protected["view"],
                                                    browser=self._parts.accounts.page_value(session) if protected["matter"] and not protected.get("feedback") else None)
                if protected.get("fault_notice") and protected.get("fault_presentation"):
                    H88.uses("fault_present",self._parts.store.fault_present)(account=member.account,
                        member=self.private.fault_member(member),presentation=protected["fault_presentation"],delivery=delivery)
                return {"confirmed": True}
            guard = self.private_guard(context, document, session, bool(row["matter_issue"]), None if protected.get("feedback") else protected["matter"], protected["requires_declaration"],
                                       protected.get("owner_kind"), protected.get("folder_issue", False), protected.get("export_issue", False),
                                       protected.get("feedback"),protected.get("owner_panel"),protected.get("fault_notice",False),delivery)
            return {"digest": self.private.reveal(delivery, guard)}

    def _sign_out(self, *, session: str) -> dict[str, Any]:
        with self._commands:
            account = self.who(session)
            restricted = self.restricted(session)
            self._parts.accounts.leave(session)
            if not restricted:
                self._parts.store.view_close(account=account, browser=self._parts.accounts.page_value(session))
        return {}

    # ----------------------------------------------------------------------------------------- H2, H5 and H7, work on a matter ---

    def _standing_for_export(self,account,matter):
        edition=self._standing_edition()
        if self._parts.standing_edition and not edition:
            raise Failure("library.unavailable",kind="StandingEdition")
        if self._compare_on_open and edition:
            return self._compare_on_open(account=account,matter=matter,edition=edition,epoch=self.private.faults.assess())["standing"]
        return None

    def _export_file(self, *, account, matter, browser, view, number, format, caution):
        scope = dict(account=account, matter=matter, browser=browser, view=view)
        self._parts.store.check_read_view(**scope)
        self._standing_for_export(account,matter)
        edition=self._standing_edition()
        render = H9.uses("render", Export(self._parts.store, converter=self._parts.export_converter, temporary_root=self._parts.export_temp).render)
        entry=f"M{number}" if type(number) is int else number
        sealed = render(account=account,matter=matter,entry=entry,format=format,caution=caution)
        self._parts.store.check_read_view(**scope)
        if self._standing_edition()!=edition:
            raise Failure("handover.refused",kind="StandingChanged")
        self._standing_for_export(account,matter)
        source=self._parts.store.export_source(account=account,matter=matter,entry=entry)
        if source["key"]!=sealed["projection"]:
            raise Failure("handover.refused",kind="ExportChanged")
        return sealed | {"caution":caution,"entry":number,**({"comparison_scope":[int(label[1:]) for label in source["comparison_scope"]]} if source.get("comparison_scope") else {})}

    def _acknowledge(self, *, account, matter, browser, view, number):
        self._parts.store.check_read_view(account=account, matter=matter, browser=browser, view=view)
        return self._parts.store.acknowledge_objections(account=account, matter=matter, browser=browser, view=view, entry=f"M{number}",
                                                        request=identifiers.new("request"))

    def _correct_paper(self, **given):
        """CR-28: the advocate's own word on what the list says of a paper."""
        self._parts.store.check_read_view(**{name: given[name] for name in ("account", "matter", "browser", "view")})
        return self._parts.store.correct_paper(**given, request=identifiers.new("request"))

    def _send(self, *, account: str, matter: str, words: str, request: str, expected_revision: int,
              answers: int | None = None, browser: str | None = None, view: str | None = None,
              effort: str = "medium") -> dict[str, Any]:
        if not browser or not view:
            raise Failure("access.not_yours")
        self.check_view(account, {"browser": browser, "view": view, "matter": matter})
        sent = self._parts.store.send_in_view(account=account, matter=matter, words=words, request=request,
                                      expected_revision=expected_revision, answers=f"M{answers}" if answers is not None else None,
                                      browser=browser, view=view, effort=effort)
        return {"matter": sent["matter"], "number": _place(sent["entry"]), "request": request, "ahead": sent["ahead"]}

    def read_scope(self, session: str, account: str, matter: str, view: str | None = None) -> dict[str, Any]:
        browser = self._parts.accounts.page_value(session)
        if fingerprint().problem(view):
            raise Failure("access.not_yours")
        scope = dict(account=account, matter=matter, browser=browser, view=view)
        self.verify_read(session, scope)
        return scope

    def stream_scope(self, session: str, account: str, matter: str) -> dict[str, Any]:
        current = self._parts.store.view_current(account=account, browser=self._parts.accounts.page_value(session))
        return self.read_scope(session, account, matter, current["view"])

    def verify_read(self, session: str, scope: dict[str, Any]) -> None:
        if self.restricted(session):
            raise Failure("access.suspended")
        if self.who(session) != scope["account"]:
            raise Failure("access.not_signed_in")
        self._parts.store.check_read_view(**scope)

    def _matters(self, *, account: str) -> dict[str, Any]:
        return self._parts.store.list(account=account, with_position=True)

    def _apply_control(self, *, account: str, matter: str, control: str, **fields: Any) -> dict[str, Any]:
        found = self._parts.store.open(account=account, matter=matter)
        turn = found["turn_id"]
        if not secrets.compare_digest(control, self._parts.accounts.control_reference(account, matter, turn)):
            raise Failure("handover.refused", kind="InboxChanged")
        result = self._control_turn(account=account, matter=matter, turn=turn, **fields)
        return {"state": result["state"], "change": result["change"], "control": control}

    def _status(self, found, account, matter, view):
        return {
            **({"standing_change":found["standing_change"]} if found.get("standing_change") else {}),
            **({"board_steps":found["board_steps"]} if found.get("board_steps") else {}),
            **({"legal": True} if found.get("legal") else {}), **({"unreviewed": found["unreviewed"]} if found.get("unreviewed") else {}),
            **({"reading_later": True} if found.get("reading_later") else {}),
            "view": view, "last": found["last"], "revision": found["revision"], "entry_last": found["entry_last"],
            "reset": found["reset"], "progress": found["progress"], "state": found["turn"], "ahead": found["ahead"],
            "control": self._parts.accounts.control_reference(account, matter, found["turn_id"]), "turn_change": found["turn_change"],
            "told": told(found["code"]) if found.get("code") else None,
        }

    def _follow(self, *, account: str, matter: str, browser: str, view: str, after: int = 0, wait: int = 0) -> dict[str, Any]:
        found = self._parts.store.status_in_view(account=account, matter=matter, browser=browser, view=view, after=after, wait=wait)
        return self._status(found, account, matter, view)

    def _present(self, *, account: str, matter: str, browser: str, view: str, after: int = 0) -> dict[str, Any]:
        found = self._parts.store.open_in_view(account=account, matter=matter, browser=browser, view=view, after=after)
        standing=self._parts.store.standing_status(account=account,matter=matter) if hasattr(self._parts.store,"standing_status") else {}
        if self._parts.standing_edition and not self._standing_edition():
            standing={"standing":{"state":"held","notice":"The currently held publication could not be verified. Earlier work remains historical."}}
        return {**self._status(found, account, matter, view), "name": found["name"], "now": clock.now(), "board": _shown_board(found["board"]),
            **({"findings": labels.left_out(found["findings"])} if found.get("findings") else {}),
            **standing,
            "entries": [{"number": _place(one["label"]), "whose": one["whose"], "words": _its_words(one), "at": one["at"],
                         "sources": [_to_its_reader(source["called"]) for source in one["cites"]],
                         "answers": _place(one["answers"]) if one.get("answers") else None,
                         **({"draft": {"previous": _place(one["draft"]["previous"]) if one["draft"].get("previous") else None,
                                       **({"incomplete": True} if one["draft"].get("incomplete") else {})}}
                            if one.get("draft") else {}),
                         **({"export_state": one["export_state"]} if one.get("export_state") else {}),
                         **({"fault_held":True} if one.get("fault_held") else {}),
                         **({"objections": _shown_objections(one["objections"])} if one.get("objections") else {}),
                         **{field: one[field] for field in ("days_left", "law_as_of", "courts", "not_found", "rehearsal") if one.get(field)},
                         **({"rehearsed": True} if one.get("rehearsed") else {})} for one in found["entries"]],
        }

    def _passage(self, *, account: str, matter: str, browser: str, view: str, number: int, source: int) -> dict[str, Any]:
        found = self._parts.store.passage_in_view(account=account, matter=matter, browser=browser, view=view, entry=f"M{number}", source=source)
        return found | {"called": _to_its_reader(found["called"])}


#: Two characters that stand for nothing in any writing. Between them is the number of the source that a reply cites there.
_OPENS, _CLOSES = "\ue000", "\ue001"


def _shown_objections(objections: dict[str, Any]) -> dict[str, Any]:
    """The objections as the page shows them: faults first, with no label in their words, since they come with no sources of their own. What
    code's own checks could not confirm (CR-06) is kept apart from what the independent reading raised."""
    def plain(one: dict[str, Any]) -> dict[str, Any]:
        return one | {"about": labels.left_out(one["about"]), "wrong": _to_its_reader(labels.left_out(one["wrong"]))}
    points = sorted(objections["points"], key=lambda one: one["weight"] != "must fix")
    return objections | {"points": [plain(one) for one in points], **({"checks": [plain(one) for one in objections["checks"]]} if objections.get("checks") else {})}


def _its_words(entry: dict[str, Any]) -> str:
    """What stands in the conversation: the advocate's words as they were typed, and NM's with their sources in place of the labels."""
    return _unmarked(entry["words"]) if entry["whose"] == "message" else _without_labels(entry["words"], entry["cites"])


def _unmarked(words: str) -> str:
    return words.replace(_OPENS, " ").replace(_CLOSES, " ")


def _without_labels(words: str, cites: list[dict[str, str]]) -> str:
    """NM's words with the number of its source wherever a label stands. A label that stands for nothing is left out: NM's own checks say so below."""
    place = {one["label"]: at for at, one in enumerate(cites, 1)}
    return labels.rewritten(_unmarked(words), lambda label: f"{_OPENS}{place[label]}{_CLOSES}" if label in place else "")


def _shown_board(board: dict[str, Any]) -> dict[str, Any]:
    """The board as the page is given it: each item's words carry the numbers of its reply's sources, named as that reply names them,
    and never a label."""
    def shown(item: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
        cites = item.get("cites") or []
        item = {name: value for name, value in item.items() if name != "cites"}
        for name in fields:
            if item.get(name):
                item[name] = _without_labels(item[name], cites)
        return item | {"sources": [_to_its_reader(one["called"]) for one in cites]}
    board = dict(board)
    board["issues"] = [shown(one, ("standing",)) for one in board["issues"]]
    board["questions"] = [shown(one, ("words",)) for one in board["questions"]]
    if board.get("situation"):
        board["situation"] = shown(board["situation"], ("stage", "urgent", "next", "missing"))
    board["last_days"] = [one | {name: labels.left_out(one[name]) for name in ("purpose", "working")} for one in board["last_days"]]
    if board.get("in_steps"):
        board["in_steps"] = [one | {"source": _to_its_reader(one["source"])} for one in board["in_steps"]]
    return board


def _to_its_reader(called: str) -> str:
    return called.replace("the advocate's", "your")


def _place(label: str) -> int:
    """A message's place in the conversation. The page is never sent a label."""
    return labels.read(label).number
