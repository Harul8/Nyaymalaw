"""S41 synthetic feasibility experiment, never an application route.

One browser origin, actual Web Locks and SharedWorker, and a local durable
membership and retirement receipt. The fixture deliberately models continuity
loss and refuses it while a previous private screen may survive.
"""
from __future__ import annotations

import os
import re
import socket
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse, Response
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MARKERS = {"A": "AMBER-41: invented private notice", "B": "KITE-44: invented private studio"}
CAUTION = "NM is built for lawyers. Do not act on its replies or drafts without a lawyer."
HTML = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Browser continuity rehearsal</title><style>body{font:18px system-ui;margin:1rem;max-width:56rem}button{font:inherit;margin:.4rem;padding:.5rem}#private{background:#e2e8f0;padding:1rem;white-space:pre-wrap}</style>
<main><h1>Synthetic browser continuity rehearsal</h1><p id="status" role="status">Waiting behind a neutral screen.</p>
<button id="open">Open private view</button><button id="retire">Conceal and retire</button><button id="retry">Retry retirement</button>
<p id="private" hidden></p></main><script src="/experiment.js"></script></html>"""
WORKER = r"""
let held = null;
onconnect = (event) => {
  const port = event.ports[0];
  port.onmessage = ({data}) => {
    if (data.action === "claim") {
      if (held === null) held = data.view;
      port.postMessage(held === data.view);
    } else if (data.action === "release") {
      if (held === data.view) held = null;
      port.postMessage(true);
    } else if (data.action === "fixture-loss") {
      held = null;
      port.postMessage(true);
    }
  };
};
"""
PAGE = r"""
const at = (id) => document.getElementById(id);
const actor = new URL(location.href).searchParams.get("actor");
const view = crypto.randomUUID();
const port = new SharedWorker("/worker.js", "synthetic-private-view").port;
port.start();
let unlock = null, workerHeld = false, generation = null, challenge = null;
let opening = false, active = false, retiring = false;
let membershipProof = "synthetic-profile";
function status(text) { at("status").textContent = text; }
function conceal() { at("private").textContent = ""; at("private").hidden = true; }
function tellWorker(action) {
  return new Promise((resolve) => {
    port.onmessage = (event) => resolve(event.data);
    port.postMessage({action, view});
  });
}
async function acquireLock() {
  if (unlock) return true;
  return new Promise((resolve) => {
    navigator.locks.request("synthetic-private-view", {ifAvailable:true}, (lock) => {
      if (!lock) { resolve(false); return; }
      return new Promise((release) => { unlock = release; resolve(true); });
    });
  });
}
async function release() {
  if (workerHeld) { await tellWorker("release"); workerHeld = false; }
  if (unlock) { const old = unlock; unlock = null; old(); }
}
async function call(path, body) {
  const response = await fetch(path, {method:"POST", headers:{"content-type":"application/json"},
    body:JSON.stringify(body)});
  return await response.json();
}
at("open").onclick = async () => {
  if (opening || active || retiring) return;
  opening = true;
  try {
  if (!await acquireLock()) { status("Local lock held. Waiting."); return; }
  if (!await tellWorker("claim")) { status("Local worker held. Waiting."); await release(); return; }
  workerHeld = true;
  const result = await call("/open", {actor, view, proof:membershipProof});
  if (!result.allowed) {
    status(result.reason === "declaration" ? "Declaration unavailable or changing. Private material remains on hold."
      : "Server holds private material. Return to the earlier view.");
    await release(); return;
  }
  if (generation !== result.generation) challenge = null;
  generation = result.generation;
  active = true;
  at("private").textContent = result.words;
  at("private").hidden = false;
  status("Current synthetic private view.");
  } finally { opening = false; }
};
async function retire() {
  if (opening || retiring) return;
  if (generation === null) { status("No current view."); return; }
  retiring = true;
  conceal();
  challenge = challenge || crypto.randomUUID();
  try {
    const receipt = await call("/retire", {view, generation, challenge, proof:membershipProof});
    if (!receipt.retired || receipt.receipt !== challenge) { status("Retirement refused. Private view remains concealed."); return; }
    await release();
    active = false;
    status("Retirement confirmed.");
  } catch { status("Clearance response lost. Still holding local controls. Retry retirement."); }
  finally { retiring = false; }
}
at("retire").onclick = retire;
at("retry").onclick = retire;
// These methods simulate control loss on disposable test pages only.
window.fixture = {
  loseLock: () => { if (unlock) { const old = unlock; unlock = null; old(); } },
  loseWorker: async () => { await tellWorker("fixture-loss"); workerHeld = false; },
  loseLink: () => { membershipProof = ""; },
  restoreLink: () => { membershipProof = "synthetic-profile"; }
};
"""


class Store:
    """Small synthetic server state; only receipts and test IDs are persistent."""

    def __init__(self, path: Path):
        self.path = path
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS membership (id INTEGER PRIMARY KEY, view TEXT, actor TEXT, generation INTEGER NOT NULL, suspended INTEGER NOT NULL);
                INSERT OR IGNORE INTO membership VALUES (1, NULL, NULL, 0, 0);
                CREATE TABLE IF NOT EXISTS receipt (challenge TEXT PRIMARY KEY, view TEXT NOT NULL, generation INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS delivered (actor TEXT, view TEXT, generation INTEGER);
                CREATE TABLE IF NOT EXISTS declaration (actor TEXT PRIMARY KEY, effective TEXT NOT NULL,
                    revision INTEGER NOT NULL, pending TEXT);
                INSERT OR IGNORE INTO declaration VALUES ('A','declared',1,NULL);
                INSERT OR IGNORE INTO declaration VALUES ('B','declared',1,NULL);
                CREATE TABLE IF NOT EXISTS presentation (actor TEXT, view TEXT, generation INTEGER,
                    declaration_revision INTEGER, caution INTEGER, payload BLOB);
            """)

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def open(self, body):
        view, actor, proof = body.get("view"), body.get("actor"), body.get("proof")
        if actor not in MARKERS or proof != "synthetic-profile" or not isinstance(view, str):
            return {"allowed": False}
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM membership").fetchone()
            if current["suspended"] or current["view"] not in (None, view):
                return {"allowed": False}
            if current["view"] == view and current["actor"] != actor:
                return {"allowed": False}
            declared = db.execute("SELECT * FROM declaration WHERE actor=?", (actor,)).fetchone()
            if declared["effective"] == "unknown" or declared["pending"] is not None:
                return {"allowed": False, "reason": "declaration"}
            generation = current["generation"] + (current["view"] is None)
            db.execute("UPDATE membership SET view=?, actor=?, generation=?", (view, actor, generation))
            db.execute("INSERT INTO delivered VALUES (?, ?, ?)", (actor, view, generation))
            caution = declared["effective"] == "undeclared"
            words = MARKERS[actor] + ("\n" + CAUTION if caution else "")
            db.execute("INSERT INTO presentation VALUES (?,?,?,?,?,?)",
                       (actor, view, generation, declared["revision"], int(caution), words.encode()))
            return {"allowed": True, "generation": generation, "words": words}

    def retire(self, body):
        view, generation, challenge = [body.get(k) for k in ("view", "generation", "challenge")]
        if body.get("proof") != "synthetic-profile" or not isinstance(challenge, str):
            return {"retired": False}
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT view,generation FROM receipt WHERE challenge=?", (challenge,)).fetchone()
            if old:
                return {"retired": True, "receipt": challenge} if tuple(old) == (view, generation) else {"retired": False}
            current = db.execute("SELECT * FROM membership").fetchone()
            if current["view"] != view or current["generation"] != generation:
                return {"retired": False}
            db.execute("INSERT INTO receipt VALUES (?,?,?)", (challenge, view, generation))
            # In this feasibility fixture the retirement receipt and declaration
            # transition commit together. No change clears an unfinished view.
            db.execute("UPDATE declaration SET effective=pending, revision=revision+1, pending=NULL "
                       "WHERE actor=? AND pending IS NOT NULL", (current["actor"],))
            db.execute("UPDATE membership SET view=NULL, actor=NULL")
            return {"retired": True, "receipt": challenge}

    def receipts(self):
        with closing(self.connect()) as db:
            return [tuple(row) for row in db.execute("SELECT challenge, view, generation FROM receipt ORDER BY generation")]

    def counts(self):
        with closing(self.connect()) as db:
            return dict(db.execute("SELECT actor,count(*) FROM delivered GROUP BY actor"))

    def current(self):
        with closing(self.connect()) as db:
            return dict(db.execute("SELECT * FROM membership").fetchone())

    def suspend(self):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE membership SET suspended=1")

    def declaration(self, actor):
        with closing(self.connect()) as db:
            return dict(db.execute("SELECT * FROM declaration WHERE actor=?", (actor,)).fetchone())

    def change_declaration(self, actor, effective):
        """Synthetic operator input. A holder must retire before a change takes effect."""
        assert actor in MARKERS and effective in ("declared", "undeclared", "unknown")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT actor FROM membership").fetchone()
            if current["actor"] == actor:
                db.execute("UPDATE declaration SET pending=? WHERE actor=?", (effective, actor))
            else:
                db.execute("UPDATE declaration SET effective=?,revision=revision+1,pending=NULL WHERE actor=?", (effective, actor))

    def presentations(self):
        with closing(self.connect()) as db:
            return [tuple(row) for row in db.execute("SELECT actor,declaration_revision,caution,payload FROM presentation ORDER BY rowid")]


@contextmanager
def served(store, port):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    @app.get("/")
    def page():
        return HTMLResponse(HTML, headers={"Cache-Control": "no-store"})
    @app.get("/experiment.js")
    def script():
        return Response(PAGE, media_type="application/javascript")
    @app.get("/worker.js")
    def worker():
        return Response(WORKER, media_type="application/javascript")
    @app.post("/open")
    def open_(body: dict):
        return JSONResponse(store.open(body), headers={"Cache-Control": "no-store"})
    @app.post("/retire")
    def retire(body: dict):
        return JSONResponse(store.retire(body), headers={"Cache-Control": "no-store"})
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        until = time.monotonic()+10
        while not server.started and thread.is_alive() and time.monotonic()<until:
            time.sleep(.02)
        assert server.started
        yield
    finally:
        server.should_exit = True
        thread.join(10)
        assert not thread.is_alive()


def free_port():
    with closing(socket.socket()) as free:
        free.bind(("127.0.0.1",0))
        return free.getsockname()[1]


def page_for(context, home, actor):
    page = context.new_page()
    page.goto(home + "/?actor=" + actor)
    return page


def screenshot(page, filename):
    evidence = os.environ.get("NM_BROWSER_EVIDENCE_DIR")
    if evidence:
        destination = Path(evidence).resolve(strict=True)
        assert destination.is_relative_to(ROOT)
        page.screenshot(path=destination / (filename + ".png"))


def guarded_context(browser, home, width):
    context = browser.new_context(viewport={"width": width, "height": 800}, service_workers="block")
    blocked = []
    def gate(route):
        if route.request.url.startswith(home + "/"):
            route.continue_()
        else:
            blocked.append(route.request.url)
            route.abort()
    context.route("**/*",gate)
    return context, blocked


@pytest.mark.browser
def test_ft41_lost_retirement_acknowledgement_restart_and_stale_retry(tmp_path):
    store, port = Store(tmp_path/"membership.db"), free_port()
    home = f"http://127.0.0.1:{port}"
    with sync_playwright() as play, play.chromium.launch() as browser:
        context, blocked = guarded_context(browser,home,1280)
        with served(store,port):
            a,b = page_for(context,home,"A"),page_for(context,home,"B")
            a.get_by_role("button",name="Open private view").click()
            expect(a.locator("#private")).to_have_text(MARKERS["A"])
            b.get_by_role("button",name="Open private view").click()
            expect(b.get_by_role("status")).to_contain_text("Local lock held")
            screenshot(b,"S41-A-local-hold")
            lost_receipts = []
            def lose_reply(route):
                lost_receipts.append(route.fetch().json())
                route.abort()
            a.route("**/retire",lose_reply,times=1)
            a.get_by_role("button",name="Conceal and retire").click()
            expect(a.get_by_role("status")).to_contain_text("Clearance response lost")
            expect(a.locator("#private")).to_be_hidden()
            assert store.current()["view"] is None
            assert store.counts()=={"A":1}
            screenshot(a,"S41-A-ack-lost")
        # Same local profile, old page still alive. Restart the independent synthetic state.
        reopened=Store(tmp_path/"membership.db")
        with served(reopened,port):
            with a.expect_response("**/retire") as response:
                a.get_by_role("button",name="Retry retirement").click()
            assert response.value.json() == lost_receipts[0]
            expect(a.get_by_role("status")).to_have_text("Retirement confirmed.")
            b.get_by_role("button",name="Open private view").click()
            expect(b.locator("#private")).to_have_text(MARKERS["B"])
            screenshot(b,"S41-A-B-admitted")
            with a.expect_response("**/retire") as stale:
                a.get_by_role("button",name="Retry retirement").click()
            assert stale.value.json() == lost_receipts[0]
            expect(a.get_by_role("status")).to_have_text("Retirement confirmed.")
            expect(b.locator("#private")).to_be_visible()
            expect(a.locator("#private")).to_be_hidden()
            assert reopened.current()["actor"]=="B" and reopened.counts()=={"A":1,"B":1}
        assert not blocked
        context.close()


@pytest.mark.browser
@pytest.mark.parametrize("lost",["worker","lock","both","link","eviction","all","suspension","vanished"])
def test_st41_independent_losses_hold_private_bytes(tmp_path,lost):
    store,port=Store(tmp_path/"membership.db"),free_port()
    home=f"http://127.0.0.1:{port}"
    with sync_playwright() as play,play.chromium.launch() as browser,served(store,port):
        context,blocked=guarded_context(browser,home,390)
        a,b=page_for(context,home,"A"),page_for(context,home,"B")
        a.get_by_role("button",name="Open private view").click()
        expect(a.locator("#private")).to_have_text(MARKERS["A"])
        second=None
        if lost in ("worker","both","eviction","all"):
            a.evaluate("fixture.loseWorker()")
        if lost in ("lock","both","eviction","all"):
            a.evaluate("fixture.loseLock()")
        if lost == "link":
            second,extra=guarded_context(browser,home,390)
            b=page_for(second,home,"B")
            b.evaluate("fixture.loseLink()")
        if lost in ("eviction","all"):
            a.evaluate("localStorage.setItem('synthetic-canary', 'held')")
            assert a.evaluate("localStorage.getItem('synthetic-canary')") == "held"
            cdp = context.new_cdp_session(a)
            cdp.send("Storage.clearDataForOrigin", {"origin":home,"storageTypes":"all"})
            cdp.detach()
            assert a.evaluate("localStorage.getItem('synthetic-canary')") is None
            if lost == "all":
                b.evaluate("fixture.loseLink()")
        if lost=="suspension":
            store.suspend()
        if lost=="vanished":
            a.close()
        b.get_by_role("button",name="Open private view").click()
        if lost == "vanished":
            expect(b.get_by_role("status")).to_have_text(re.compile(
                r"^(?:Local (?:lock|worker) held\. Waiting\.|Server holds private material\. Return to the earlier view\.)$"))
        else:
            expect(b.get_by_role("status")).to_contain_text("held" if lost in ("worker","lock","suspension") else "Server holds")
        expect(b.locator("#private")).to_be_hidden()
        assert store.counts()=={"A":1}
        if not a.is_closed():
            # The old screen may be visible even when both local protections disappear.
            expect(a.locator("#private")).to_be_visible()
            screenshot(a,"S41-B-old-"+lost)
        screenshot(b,"S41-B-denied-"+lost)
        if not a.is_closed() and lost!="suspension":
            a.get_by_role("button",name="Conceal and retire").click()
            expect(a.get_by_role("status")).to_have_text("Retirement confirmed.")
            if second or lost == "all":
                b.evaluate("fixture.restoreLink()")
            b.get_by_role("button",name="Open private view").click()
            expect(b.locator("#private")).to_have_text(MARKERS["B"])
            assert store.counts()=={"A":1,"B":1}
            screenshot(b,"S41-B-recovered-"+lost)
        elif not a.is_closed():
            a.get_by_role("button",name="Conceal and retire").click()
            expect(a.get_by_role("status")).to_have_text("Retirement confirmed.")
            b.get_by_role("button",name="Open private view").click()
            expect(b.get_by_role("status")).to_contain_text("Server holds")
            assert store.counts()=={"A":1}
        else:
            # No known safe retirement from a disappeared client. Denial is a feasibility outcome.
            assert store.current()["actor"]=="A" and store.receipts()==[]
        if second:
            assert not extra
            second.close()
        assert not blocked
        context.close()

@pytest.mark.browser
def test_ft41_refused_retirement_and_repeat_switch(tmp_path):
    store, port = Store(tmp_path / "membership.db"), free_port()
    home = f"http://127.0.0.1:{port}"
    with sync_playwright() as play, play.chromium.launch() as browser, served(store, port):
        context, blocked = guarded_context(browser, home, 1280)
        a, b = page_for(context, home, "A"), page_for(context, home, "B")
        a.get_by_role("button", name="Open private view").click()
        expect(a.locator("#private")).to_have_text(MARKERS["A"])
        original = store.current()
        # Repeated open while active is ignored before any private response can be queued.
        a.get_by_role("button", name="Open private view").click()
        assert store.counts() == {"A": 1}
        a.evaluate("fixture.loseLink()")
        with a.expect_response("**/retire") as refused:
            a.get_by_role("button", name="Conceal and retire").click()
        assert refused.value.json() == {"retired": False}
        expect(a.get_by_role("status")).to_contain_text("Retirement refused")
        expect(a.locator("#private")).to_be_hidden()
        assert store.current() == original and store.receipts() == []
        b.get_by_role("button", name="Open private view").click()
        expect(b.get_by_role("status")).to_contain_text("Local lock held")
        screenshot(a, "S41-refused")
        assert store.counts() == {"A": 1}
        a.evaluate("fixture.restoreLink()")
        a.get_by_role("button", name="Retry retirement").click()
        expect(a.get_by_role("status")).to_have_text("Retirement confirmed.")
        assert len(store.receipts()) == 1
        for current, following, actor in ((b, a, "B"), (a, b, "A")):
            current.get_by_role("button", name="Open private view").click()
            expect(current.locator("#private")).to_have_text(MARKERS[actor])
            current.get_by_role("button", name="Conceal and retire").click()
            expect(current.get_by_role("status")).to_have_text("Retirement confirmed.")
            expect(current.locator("#private")).to_be_hidden()
        assert store.counts() == {"A": 2, "B": 1}
        receipts = store.receipts()
        assert len(receipts) == 3 and len({r[0] for r in receipts}) == 3
        assert [r[2] for r in receipts] == [1, 2, 3]
        assert store.current()["view"] is None and not blocked
        screenshot(a, "S41-repeat-return")
        context.close()


@pytest.mark.browser
def test_s41_declarations_both_transitions_and_unknown_recheck(tmp_path):
    store, port = Store(tmp_path / "membership.db"), free_port()
    home = f"http://127.0.0.1:{port}"
    with sync_playwright() as play, play.chromium.launch() as browser:
        context, blocked = guarded_context(browser, home, 1280)
        clean = MARKERS["A"]
        warned = clean + "\n" + CAUTION

        def open_view(page, words, shot):
            with page.expect_response("**/open") as response:
                page.get_by_role("button", name="Open private view").click()
            assert response.value.json()["words"].encode() == words.encode()
            expect(page.locator("#private")).to_be_visible()
            assert page.locator("#private").text_content() == words
            screenshot(page, shot)

        with served(store, port):
            a, b = page_for(context, home, "A"), page_for(context, home, "B")
            open_view(a, clean, "S41-declaration-A-absent")
            store.change_declaration("A", "undeclared")
            assert store.declaration("A")["effective"] == "declared"
            assert store.declaration("A")["pending"] == "undeclared"
            b.get_by_role("button", name="Open private view").click()
            expect(b.get_by_role("status")).to_contain_text("Local lock held")
            assert store.counts() == {"A": 1}
            lost = []
            def lose(route):
                lost.append(route.fetch().json())
                route.abort()
            a.route("**/retire", lose, times=1)
            a.get_by_role("button", name="Conceal and retire").click()
            expect(a.get_by_role("status")).to_contain_text("Clearance response lost")
            expect(a.locator("#private")).to_be_hidden()
            assert store.declaration("A")["effective"] == "undeclared"
            assert store.declaration("A")["revision"] == 2
            screenshot(a, "S41-declaration-lost-ack")
        store = Store(tmp_path / "membership.db")
        with served(store, port):
            with a.expect_response("**/retire") as acknowledged:
                a.get_by_role("button", name="Retry retirement").click()
            assert acknowledged.value.json() == lost[0]
            expect(a.get_by_role("status")).to_contain_text("Retirement confirmed")
            open_view(a, warned, "S41-declaration-A-warning")
            store.change_declaration("A", "declared")
            assert store.declaration("A")["effective"] == "undeclared"
            assert a.locator("#private").text_content() == warned
            a.get_by_role("button", name="Conceal and retire").click()
            expect(a.get_by_role("status")).to_contain_text("Retirement confirmed")
            open_view(a, clean, "S41-declaration-A-explicit-absence")
            a.get_by_role("button", name="Conceal and retire").click()
            expect(a.get_by_role("status")).to_contain_text("Retirement confirmed")
            store.change_declaration("A", "unknown")
            with a.expect_response("**/open") as held:
                a.get_by_role("button", name="Open private view").click()
            assert held.value.json() == {"allowed": False, "reason": "declaration"}
            expect(a.get_by_role("status")).to_contain_text("Declaration unavailable or changing")
            expect(a.locator("#private")).to_be_hidden()
            screenshot(a, "S41-declaration-unknown")
            assert store.counts() == {"A": 3}
            store.change_declaration("A", "undeclared")
            open_view(a, warned, "S41-declaration-A-repeat-warning")
            a.get_by_role("button", name="Conceal and retire").click()
            expect(a.get_by_role("status")).to_contain_text("Retirement confirmed")
            open_view(b, MARKERS["B"], "S41-declaration-B-control")
        assert store.presentations() == [
            ("A", 1, 0, clean.encode()), ("A", 2, 1, warned.encode()), ("A", 3, 0, clean.encode()),
            ("A", 5, 1, warned.encode()), ("B", 1, 0, MARKERS["B"].encode())]
        assert not blocked
        context.close()


@pytest.mark.browser
def test_s41_declaration_change_while_holder_vanished_remains_held(tmp_path):
    store, port = Store(tmp_path / "membership.db"), free_port()
    home = f"http://127.0.0.1:{port}"
    with sync_playwright() as play, play.chromium.launch() as browser, served(store, port):
        context, blocked = guarded_context(browser, home, 390)
        a = page_for(context, home, "A")
        a.get_by_role("button", name="Open private view").click()
        expect(a.locator("#private")).to_have_text(MARKERS["A"])
        store.change_declaration("A", "undeclared")
        a.close()
        for actor in ("A", "B"):
            replacement = page_for(context, home, actor)
            replacement.get_by_role("button", name="Open private view").click()
            expect(replacement.get_by_role("status")).to_have_text(re.compile(
                r"^(?:Local (?:lock|worker) held\. Waiting\.|Server holds private material\. Return to the earlier view\.)$"))
            expect(replacement.locator("#private")).to_be_hidden()
            screenshot(replacement, "S41-declaration-killed-" + actor)
        assert store.declaration("A")["effective"] == "declared"
        assert store.declaration("A")["pending"] == "undeclared"
        assert store.current()["actor"] == "A"
        assert store.presentations() == [("A", 1, 0, MARKERS["A"].encode())]
        assert not store.receipts() and not blocked
        context.close()
