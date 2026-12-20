"""F-REH1 (S32): what the advocate sees while turns wait for a work slot and when storage contention sends a turn back.

FX-B1 to FX-B3 in the Phase 6 evidence (F-REH1-fix-expected.md, amended after independent review, findings 5 and R7).
Practice matters from the ten-matter browser pack: S32-B on M3 and S32-A on M7. The words typed are the pack's opening
requests; the scripted model's replies are neutral stand-ins, never the pack's expected answers.

Contention is caused on demand at the store write that saves the reply (H26 save_reply, or issue_checked where an
independent reader checks it) on the real server, by making that write meet three serialization failures in a row: the
store's own exhausted-retries result. The lead's paid answer is already saved by then, so nothing is bought again. It is a
test-only substitute for contention under real load, which S32 measures separately on its target. The other accounts in
the burst are registered accounts working through the store directly, as a load generator.
"""
import inspect
import os
import re
import threading
import time
from pathlib import Path

import psycopg
import pytest
from playwright.sync_api import expect

from nm.shared import identifiers
from nm.shared.failures import Failure
from standins.gateway import ISSUERS, hand_in
from tests.front_door.test_in_a_browser import browser, person, write  # noqa: F401  (pytest fixtures)
from tests.registered import register

pytestmark = pytest.mark.browser

M3_ASK = ("I advise the designer as of 12 June 2024. We repaid everything. Can I tell the client that the case is over? "
          "Give the strongest contrary point.")
M7_ASK = ("I act for the family. Prepare a computation worksheet and the questions for my first conference. "
          "Tell me which number to check first.")
REPLY = "A scripted stand-in reply for this rehearsal."
WATCH = """() => {
  window.__doing = window.__doing || [];
  const note = () => {
    const doing = document.querySelector('#doing')?.textContent;
    if (doing && window.__doing.at(-1) !== doing) window.__doing.push(doing);
  };
  new MutationObserver(note).observe(document.body, {subtree: true, childList: true, characterData: true});
  note();
}"""


def _watch(page, seen):
    """Keeps each change of the line the progress panel shows, in order, across reloads (one watcher per document)."""
    taken = {"n": 0}

    def keep():
        try:
            lines = page.evaluate("() => window.__doing || []")
        except Exception:  # noqa: BLE001  the page is between documents
            return
        for one in lines[taken["n"]:]:
            if not seen or seen[-1] != one:
                seen.append(one)
        taken["n"] = len(lines)
    page.evaluate(WATCH)
    return keep


def _shot(page, name, at="#progress"):
    """A screenshot with the part being checked in view."""
    page.locator(at).last.scroll_into_view_if_needed()
    width = page.viewport_size["width"]
    page.screenshot(path=str(Path(os.environ.get("NM_P6_SHOTS", ".")) / f"FXB-{name}-{width}.png"))


def _force_clash(nm, times):
    """The next `times` attempts of the reply's save meet a serialization failure; each write tries three times."""
    kept, left = nm.nm.kept, {"n": times, "forced": 0}
    real = kept._database.write

    def write_(work, **named):
        held = inspect.getclosurevars(work).nonlocals
        if held.get("task") in ("save_reply", "issue_checked") and getattr(held.get("card"), "number", None) == "H26":
            def clashing(db):
                if left["n"]:
                    left["n"] -= 1
                    left["forced"] += 1
                    raise psycopg.errors.SerializationFailure("forced for the rehearsal")
                return work(db)
            return real(clashing, **named)
        return real(work, **named)
    kept._database.write = write_
    return left


def _progress_rows(nm, matter):
    with nm.nm.kept._database.reading() as db:
        return db.execute("SELECT count(*) FROM progress WHERE matter = ?", (matter,)).fetchone()[0]


def _matter_of(page):
    return "matter-" + re.search(r"#matter-([2-9a-z]{16})$", page.url).group(1)


def _allowance(page):
    expect(page.locator("#allowance-values")).to_have_text(re.compile(r"\d+ available"), timeout=10_000)
    words = page.locator("#allowance-values").text_content()
    available, held = (int(one) for one in re.search(r"(\d+) available · (\d+) held", words).groups())
    return available, held


def _new_matter(page):
    page.get_by_role("link", name="+ New matter").click()
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()


def _settled(nm, account, matter, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        opened = nm.nm.store.open(account=account, matter=matter)
        if opened["turn"] in ("done", "paused", "stopped"):
            return opened["turn"]
        time.sleep(0.2)
    return "unfinished"


def _registered(nm, n):
    """Another advocate's account, signed in and registered through the front door's own steps."""
    secret = nm.nm.accounts.enter("google", f"burst-advocate-{n}", f"burst.advocate.{n}@example.com", confirmed=True,
                                  issuer=ISSUERS["google"])
    assert register(nm.nm.accounts, secret)["state"] == "active"
    return nm.nm.accounts.who(secret)


def _send_as_the_page_does(nm, account, words, sent):
    """A message from another account, resent with the same request when busy (owner decision D1)."""
    request = identifiers.new("request")
    for pause in (2.0, 4.0, None):
        try:
            sent.append((account, nm.nm.store.send(account=account, matter="new", expected_revision=0, words=words,
                                                   request=request)["matter"]))
            return
        except Failure as error:
            if error.code != "store.busy" or pause is None:
                sent.append((account, error.code))
                return
            time.sleep(pause)


# --------------------------------------------------------------------------------------------- FX-B1 · S32-B on M3 ---

def test_fxb1_s32b_m3_a_short_task_in_a_separate_account_waits_readably_through_a_burst(served, person):
    def script(call):
        if "BURST-" in str(call["material"]):
            time.sleep(2.0)  # the other accounts' turns hold every work slot for a while
        return hand_in(REPLY)
    nm = served(script)
    page = person(nm)
    seen = []
    keep = _watch(page, seen)
    sent = []
    accounts = [_registered(nm, i) for i in range(11)]
    others = [threading.Thread(target=_send_as_the_page_does,
                               args=(nm, account, f"BURST-{i}. An invented question for the rehearsal.", sent))
              for i, account in enumerate(accounts)]
    for one in others:
        one.start()
    time.sleep(0.5)
    write(page, M3_ASK)
    expect(page.locator("#doing")).to_have_text("Waiting for a work slot", timeout=15_000)
    expect(page.locator("#doing-more")).to_have_text("You can close this page: the reply will be here when you come back.")
    keep()
    _shot(page, "B1-waiting")
    person.check(page)
    page.reload()  # refresh while the turn waits
    expect(page.locator(".yours .words")).to_have_text([M3_ASK])
    keep = _watch(page, seen)
    page.context.set_offline(True)  # the connection drops while the turn waits, and comes back
    page.wait_for_timeout(1500)
    page.context.set_offline(False)
    expect(page.locator(".nms .reply p")).to_have_text([REPLY], timeout=120_000)
    keep()
    _shot(page, "B1-answered", ".nms .reply")
    for one in others:
        one.join(30)
    expect(page.locator(".yours")).to_have_count(1)
    expect(page.locator(".nms .reply")).to_have_count(1)
    page.reload()
    expect(page.locator("#conversation > li")).to_have_count(2)
    finished = [_settled(nm, account, matter) for account, matter in sent if identifiers.is_identifier(matter, "matter")]
    print("FX-B1 progress lines seen", seen, "other accounts", len(sent), "finished", finished)
    assert len(sent) == 11 and len(finished) == 11, f"every burst message admitted after the page's resends: {sent}"
    assert all(state == "done" for state in finished), finished
    assert "Waiting for a work slot" in seen
    assert not any(one.startswith("NM has paused") for one in seen), "no pause is ever shown during the burst"
    person.said(page)[:] = [one for one in person.said(page) if "net::ERR_" not in one]


# --------------------------------------------------------------------------------------------- FX-B2 · S32-A on M7 ---

def test_fxb2_s32a_m7_contention_mid_turn_sends_the_turn_back_and_it_finishes_once(served, person):
    nm = served(lambda call: hand_in(REPLY))
    page = person(nm)
    before = _allowance(page)
    seen = []
    keep = _watch(page, seen)
    forced = _force_clash(nm, 3)
    write(page, M7_ASK)
    expect(page.locator(".nms .reply p")).to_have_text([REPLY], timeout=60_000)
    keep()
    _shot(page, "B2-answered-after-a-return", ".nms .reply")
    contended = _matter_of(page)
    assert forced["forced"] == 3, "the clash was actually forced: one checked-reply write ran out of tries"
    expect(page.locator(".yours")).to_have_count(1)
    expect(page.locator(".nms .reply")).to_have_count(1)
    _new_matter(page)
    after_contended = _allowance(page)
    # The same request with no clash, for comparison.
    write(page, M7_ASK)
    expect(page.locator(".nms .reply p")).to_have_text([REPLY], timeout=60_000)
    plain = _matter_of(page)
    _new_matter(page)
    after_plain = _allowance(page)
    rows = (_progress_rows(nm, contended), _progress_rows(nm, plain))
    print("FX-B2 progress lines seen", seen, "progress rows contended/plain", rows,
          "allowance before/after contended/after plain", before, after_contended, after_plain)
    assert not any(one.startswith("NM has paused") for one in seen), "the turn went back to waiting, never paused"
    assert rows[0] == rows[1], "earlier progress lines are not repeated after the return"
    assert after_contended[1] == 0 and after_plain[1] == 0, "nothing is left held"
    assert before[0] - after_contended[0] == after_contended[0] - after_plain[0], "one entitlement for the returned turn"
    person.check(page)


# ---------------------------------------------------------------------------- FX-B3 · a turn that stays contended ---

def test_fxb3_a_turn_that_stays_contended_pauses_in_plain_words_and_continue_completes_once(served, person):
    nm = served(lambda call: hand_in(REPLY))
    page = person(nm)
    before = _allowance(page)
    seen = []
    keep = _watch(page, seen)
    forced = _force_clash(nm, 10 ** 6)
    write(page, M7_ASK)
    expect(page.locator("#doing")).to_have_text("NM has paused. NM is busy. Please try again in a moment.", timeout=90_000)
    expect(page.locator("#doing-more")).to_have_text("Write to NM to carry on.")
    expect(page.get_by_role("button", name="Continue")).to_be_visible()
    keep()
    _shot(page, "B3-paused")
    person.check(page)
    attempts = forced["forced"]
    forced["n"] = 0  # the store recovers
    page.get_by_role("button", name="Continue").click()
    expect(page.locator(".nms .reply p")).to_have_text([REPLY], timeout=60_000)
    keep()
    _shot(page, "B3-continued", ".nms .reply")
    expect(page.locator(".yours")).to_have_count(1)
    expect(page.locator(".nms .reply")).to_have_count(1)
    page.reload()
    expect(page.locator("#conversation > li")).to_have_count(2)
    _new_matter(page)
    after_contended = _allowance(page)
    write(page, M7_ASK)  # the same request with no clash, for comparison
    expect(page.locator(".nms .reply p")).to_have_text([REPLY], timeout=60_000)
    _new_matter(page)
    after_plain = _allowance(page)
    print("FX-B3 progress lines seen", seen, "forced write attempts before the pause", attempts,
          "allowance before/after continued/after plain", before, after_contended, after_plain)
    assert after_contended[1] == 0 and after_plain[1] == 0, "nothing is left held after Continue"
    assert before[0] - after_contended[0] == after_contended[0] - after_plain[0], "one entitlement for the paused-and-continued turn"
    assert seen.count("NM has paused. NM is busy. Please try again in a moment.") == 1, "one pause, at the limit"
    # Seven runs of the turn (six returns, then the pause), each ending in a reply save that tried three times.
    assert attempts == 7 * 3, attempts


# ------------------------------------------------------------------------- FX-B4 · D5, writes take turns, M3 and M7 ---

def test_fxb4_d5_two_advocates_and_a_burst_send_at_once_and_every_message_is_admitted_first_time(served, person, monkeypatch):
    """Owner decision D5: NM's writes take turns. Two advocates send the pack's opening requests (M3, M7) through the page at
    the same moment as ten other registered accounts; every message is admitted at its first try, nobody is told NM is busy,
    each reply is its own, and a reload while waiting shows the one message and then its one reply.

    Amended after independent review (D5-R2, S5): a test write holds the matters write turn until the ten burst sends and both
    pages' sends are queued behind it (at most 2 s), so the page sends really meet the burst; the M7 reply is slowed so that
    the reload comes while its turn still waits or works."""
    def script(call):
        material = str(call["material"])
        if "computation worksheet" in material:
            time.sleep(3.0)
            return hand_in("A scripted stand-in reply for the M7 rehearsal.")
        time.sleep(0.5)
        if "designer" in material:
            return hand_in("A scripted stand-in reply for the M3 rehearsal.")
        return hand_in(REPLY)
    nm = served(script)
    database = nm.nm.kept._database
    queued_by, real_turn, lock = [], database._write_turn, threading.Lock()

    def write_turn(end):
        # Who found the matters write turn taken: the burst's threads, the worker, or the web server answering a page.
        if database._write_lock.locked() and not getattr(database._here, "write_turn", False):
            one = threading.current_thread()
            with lock:
                queued_by.append("burst" if one.name.startswith("burst-") else "worker" if one is nm.nm.worker else "web")
        return real_turn(end)
    monkeypatch.setattr(database, "_write_turn", write_turn)
    holding, letting_go = threading.Event(), threading.Event()

    def hold(transaction):
        transaction.execute("SELECT 1")
        holding.set()
        letting_go.wait(3)
        return "held"
    holder = threading.Thread(target=lambda: database.write(hold), daemon=True)
    first = person(nm)
    second = person(nm, code="second-advocate")
    seen = {"first": [], "second": []}
    keeps = {"first": _watch(first, seen["first"]), "second": _watch(second, seen["second"])}
    accounts = [_registered(nm, i) for i in range(10)]
    tries, refused = [], []
    start = threading.Barrier(len(accounts) + 1)

    def burst(i, account):
        start.wait(10)
        try:
            sent = nm.nm.store.send(account=account, matter="new", expected_revision=0, request=identifiers.new("request"),
                                    words=f"BURST-{i}. An invented question for the rehearsal.")
            with lock:
                tries.append((account, sent["matter"]))
        except Failure as error:
            with lock:
                refused.append((i, error.code, error.kind))
    others = [threading.Thread(target=burst, args=(i, account), name=f"burst-{i}") for i, account in enumerate(accounts)]
    for one in others:
        one.start()
    first.get_by_label("Write to NM").fill(M3_ASK)
    second.get_by_label("Write to NM").fill(M7_ASK)
    holder.start()
    assert holding.wait(10), "the test write never took the matters write turn"
    start.wait(10)
    first.get_by_role("button", name="Send").click()
    second.get_by_role("button", name="Send").click()
    held_from, gathered = time.perf_counter(), False
    while time.perf_counter() - held_from < 2.0:
        with lock:
            gathered = queued_by.count("burst") >= 10 and queued_by.count("web") >= 2
        if gathered:
            break
        time.sleep(0.02)
    held_for = time.perf_counter() - held_from
    letting_go.set()
    holder.join(10)
    with lock:
        behind = {kind: queued_by.count(kind) for kind in ("burst", "web", "worker")}
    counts = dict(database.write_turn_counts)
    print("FX-B4 queued behind the held write turn", behind, "held for", round(held_for, 3), "write turn counts", counts)
    assert gathered, f"the page sends and the burst did not all queue for the write turn within 2 s: {behind}"
    expect(second.locator(".yours .words")).to_have_text([M7_ASK], timeout=15_000)
    expect(second.locator(".nms .reply")).to_have_count(0)  # the reload below comes while the M7 turn still waits or works
    second.reload()  # refresh while the turn waits or runs
    expect(second.locator(".yours .words")).to_have_text([M7_ASK])
    keeps["second"] = _watch(second, seen["second"])
    expect(first.locator(".nms .reply p")).to_have_text(["A scripted stand-in reply for the M3 rehearsal."], timeout=90_000)
    expect(second.locator(".nms .reply p")).to_have_text(["A scripted stand-in reply for the M7 rehearsal."], timeout=90_000)
    for name, keep in keeps.items():
        keep()
    _shot(first, "B4-first-M3", ".nms .reply")
    _shot(second, "B4-second-M7", ".nms .reply")
    for one in others:
        one.join(30)
    for page in (first, second):
        expect(page.locator(".yours")).to_have_count(1)
        expect(page.locator(".nms .reply")).to_have_count(1)
        expect(page.get_by_text("NM is busy")).to_have_count(0)
        page.reload()
        expect(page.locator("#conversation > li")).to_have_count(2)
        person.check(page)
    finished = [_settled(nm, account, matter) for account, matter in tries]
    print("FX-B4 progress lines seen", seen, "burst admitted", len(tries), "refused", refused, "finished", finished)
    assert not refused and len(tries) == 10, f"every burst message admitted at its first try: {refused}"
    assert all(state == "done" for state in finished), finished
    assert not any(line.startswith("NM has paused") for lines in seen.values() for line in lines), seen
