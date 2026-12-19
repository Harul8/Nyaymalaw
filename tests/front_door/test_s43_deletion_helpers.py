"""Bridge S43 H62/H63/H79 and S18 protected terminal disposal on invented data."""
from secrets import token_hex

import pytest

from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from tests.front_door.test_signed_in import HOME, Person
from standins.gateway import ISSUERS


def identity(nm, provider="first-advocate"):
    return nm.accounts.enter("google", "google-" + provider, provider.replace("-", ".") + "@example.com",
                             confirmed=True, issuer=ISSUERS["google"])


def confirmation(nm, session):
    context, document = token_hex(32), token_hex(32)
    registered = nm.accounts.private.register(context, document, session, confirmation=True)
    return context, document, registered, nm.accounts.private.member(context, document, session)


def retire(private, context, document, receipt):
    return private.retire(context, document, receipt["generation"], receipt["clearance"])


def old_context(user):
    return user.web.cookies["__Host-nm-private"]


def issue(user, words):
    matter = user.send(words).json()["matter"]
    response = user.read(matter)
    delivery = response.headers["x-nm-delivery"]
    claim = {"document": user.web.headers["x-nm-document"], "delivery": delivery}
    assert user.web.post("/api/continuity/reveal", headers={"origin": HOME}, json=claim).status_code == 200
    assert user.web.post("/api/continuity/confirm", headers={"origin": HOME}, json=claim).status_code == 200
    return matter, delivery


def terminal(nm, account, matter=None):
    if matter:
        payload = {"kind": "matter", "matter": matter, "account": account,
                   "freeze": clock.written(clock.now()), "deadline": clock.written(clock.now()), "request_marks": []}
        scope = "matter-denial/" + matter
    else:
        access = {"account": account, "generation": 1, "freeze": clock.written(clock.now()), "deadline": clock.written(clock.now())}
        payload = {"kind": "account_close", "access": access, "matter_store": access}
        scope = "account-denial/" + account
    return nm.positions.commit(scope, 0, identifiers.new("request"), payload)


def test_it43_old_context_blocks_fresh_modal_and_closure_preserves_anonymous_barrier(whole):
    nm = whole(HOME, working=False)
    private = nm.accounts.private
    old = Person(nm)
    old.sign_in()
    account = nm.accounts.who(old.web.cookies["__Host-nm"])
    matter, delivery = issue(old, "Invented work for closure")
    original = old.web._nm_retirement
    scope = private._scope(private._context(old_context(old)))
    protected = nm.positions.read(scope)
    assert protected.payload["account_ref"] == private.account_reference(account)
    assert "account" not in protected.payload and "session" not in protected.payload
    modal_session = identity(nm)
    context, document, receipt, modal = confirmation(nm, modal_session)
    assert modal.confirmation and modal.mode == "profile"
    with pytest.raises(Failure, match="store.busy"):
        private.require_drained(account, modal)
    with pytest.raises(Failure, match="access.not_yours"):
        private.mode(context, document, modal_session, "workspace")
    # Restoring a blank local member table entry cannot clear the protected
    # old screen. Its exact retirement still works after the session is lost.
    nm.accounts._database.write(lambda db: db.execute("DELETE FROM private_member WHERE context=?", (private._context(old_context(old)),)))
    with pytest.raises(Failure, match="store.busy"):
        private.require_drained(account, modal)
    old_result = retire(private, old_context(old), original["document"], original)
    assert old_result["retired"]
    assert set(nm.positions.read(scope).payload) == {"state", "document", "generation"}
    with private.exclusion(account):
        private.require_drained(account, modal)
        frozen = terminal(nm, account)
        private.dispose_terminal(frozen)
    assert nm.positions.read("private-issue/" + delivery) is None
    assert nm.positions.read("private-issue-outcome/" + delivery) is None
    with nm.accounts._database.reading() as db:
        assert db.execute("SELECT 1 FROM private_issue WHERE account=?", (account,)).fetchone() is None
    modal_scope = private._scope(private._context(context))
    assert nm.positions.read(modal_scope).payload == {"state": "active", "terminal": True, "document": modal.document, "generation": modal.generation}
    assert retire(private, old_context(old), original["document"], original) == old_result
    private.dispose_terminal(frozen)  # idempotent, never silently clears the modal
    with pytest.raises(Failure, match="store.busy"):
        private.register(context, token_hex(32), identity(nm, "second-advocate"))
    with pytest.raises(Failure, match="access.not_yours"):
        private.register(token_hex(32), token_hex(32), identity(nm))
    nm.accounts._database.write(lambda db: db.execute("DELETE FROM private_member WHERE context=?", (modal.context,)))
    result = retire(private, context, document, receipt)
    assert result["retired"] and retire(private, context, document, receipt) == result
    assert private.reconciled(context, document, receipt["generation"]) == result
    assert private.register(context, token_hex(32), identity(nm, "second-advocate"))["signed_in"]


def test_it43_lost_protected_retirement_requires_exact_reconciliation(whole, monkeypatch):
    nm = whole(HOME, working=False)
    old = Person(nm)
    old.sign_in()
    private = nm.accounts.private
    account = nm.accounts.who(old.web.cookies["__Host-nm"])
    original = old.web._nm_retirement
    _, _, _, modal = confirmation(nm, identity(nm))
    commit = nm.positions.commit

    def lose(scope, expected, operation, payload):
        result = commit(scope, expected, operation, payload)
        if operation.startswith("retire/"):
            raise Failure("store.busy")
        return result

    monkeypatch.setattr(nm.positions, "commit", lose)
    with pytest.raises(Failure, match="store.busy"):
        retire(private, old_context(old), original["document"], original)
    with pytest.raises(Failure, match="store.busy"):
        private.require_drained(account, modal)
    assert private.reconciled(old_context(old), original["document"], original["generation"]) == {"retired": False}
    nm.accounts._database.write(lambda db: db.execute("DELETE FROM private_member WHERE context=?", (private._context(old_context(old)),)))
    with pytest.raises(Failure, match="store.busy"):
        private.require_drained(account, modal)
    monkeypatch.setattr(nm.positions, "commit", commit)
    assert retire(private, old_context(old), original["document"], original)["retired"]
    with private.exclusion(account):
        private.require_drained(account, modal)


def test_it43_matter_terminal_purges_only_its_content_issue_and_outcome(whole):
    nm = whole(HOME, working=False)
    user = Person(nm)
    user.sign_in()
    private = nm.accounts.private
    account = nm.accounts.who(user.web.cookies["__Host-nm"])
    first, issue1 = issue(user, "Invented matter to purge")
    second, issue2 = issue(user, "Invented other matter to preserve")
    first_receipt = nm.positions.read("private-issue/" + issue1)
    with private.exclusion(account):
        receipt = terminal(nm, account, first)
        private.dispose_terminal(receipt)
        private.dispose_terminal(receipt)
    assert nm.positions.read("private-issue/" + issue1) is None
    assert nm.positions.read("private-issue-outcome/" + issue1) is None
    assert nm.positions.read("private-issue/" + issue2).payload["matter"] == second
    assert nm.positions.read("private-issue-outcome/" + issue2).payload["matter"] == second
    with nm.accounts._database.reading() as db:
        rows = db.execute("SELECT id,matter FROM private_issue WHERE account=?", (account,)).fetchall()
        assert [tuple(row) for row in rows] == [(issue2, second)]
    blocked = identifiers.new("request")
    with pytest.raises(Failure, match="access.not_yours"):
        nm.positions.commit("private-issue/" + blocked, 0, "issue/" + blocked, first_receipt.payload)
    assert nm.positions.read("private-issue/" + blocked) is None
    assert user.web.get("/api/me").status_code == 200


def test_it43_independent_only_issue_disposes_after_terminal_restore(whole):
    nm = whole(HOME, working=False)
    user = Person(nm)
    user.sign_in()
    account = nm.accounts.who(user.web.cookies["__Host-nm"])
    first, issued = issue(user, "Invented issue retained only independently")
    other, sibling = issue(user, "Invented unrelated surviving issue")
    # An older cutoff or interrupted local commit leaves independent evidence
    # but no local P2 issue row. The terminal receipt still governs it.
    nm.accounts._database.write(lambda db: db.execute("DELETE FROM private_issue WHERE id=?", (issued,)))
    receipt = terminal(nm, account, first)
    nm.accounts.private.reconcile_matter_terminals()
    assert nm.positions.read("private-issue/" + issued) is None
    assert nm.positions.read("private-issue-outcome/" + issued) is None
    assert nm.positions.read("private-issue/" + sibling).payload["matter"] == other
    assert nm.positions.read("private-issue-outcome/" + sibling).payload["matter"] == other
    nm.accounts.private.reconcile_matter(receipt)
    assert nm.positions.read("private-issue/" + sibling) is not None

def test_it43_terminal_purge_reconciles_only_exact_older_retired_local_generation(whole):
    nm = whole(HOME, working=False)
    private = nm.accounts.private
    first = Person(nm)
    first.sign_in()
    account = nm.accounts.who(first.web.cookies["__Host-nm"])
    raw_context = old_context(first)
    context = private._context(raw_context)
    receipt = first.web._nm_retirement
    with nm.accounts._database.reading() as db:
        stale = dict(db.execute("SELECT * FROM private_member WHERE context=?", (context,)).fetchone())
    retire(private, raw_context, receipt["document"], receipt)
    next_session, next_doc = identity(nm, "second-advocate"), token_hex(32)
    next_receipt = private.register(raw_context, next_doc, next_session)
    head = nm.positions.read(private._scope(context))
    # A cutoff has only A's older active local row, not its retirement or B.
    nm.accounts._database.write(lambda db: (db.execute("DELETE FROM private_member WHERE context=?", (context,)),
        db.execute("DELETE FROM private_retirement WHERE context=?", (context,)),
        db.execute("INSERT INTO private_member VALUES (?,?,?,?,?,?,?,?,?)",
                   tuple(stale[field] for field in ("context","generation","document","clearance","account","session","state","mode","position")))))
    private.dispose_terminal(terminal(nm, account))
    assert nm.positions.read(private._scope(context)) == head
    assert private.reconciled(raw_context, receipt["document"], receipt["generation"])["retired"]
    assert private.register(raw_context, next_doc, next_session) == next_receipt
    assert private.member(raw_context, next_doc, next_session).account != account