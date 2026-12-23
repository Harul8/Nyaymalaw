"""S13 safe progress, scoped saved workspace and original positions on real PG/Chromium."""
from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.checks import Checks
from nm.engine import Engine
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, hand_in, in_order
from standins.library import LibraryStandIn
from tests.pg_rehearsal import temporary_cluster
from tests.test_s2_invariants import _served, _screenshot
from tests.registered import browser_private_headers
from tests.test_s3_invariants import _browser, _type
from tests.test_s35_intake import _exercise, _query, _stage_status
from tests.test_s7_media import AUDIO, Media
from tests.test_s10_research import _matter_inputs
from tests.test_s11_review import SEARCH, OPEN, decision
from tests.legal_work import begun
from tests.recent_work import choose_matter, expect_listed, open_board


def _upload(page, data, name, kind, words):
    field = page.get_by_label("Approved PDF papers")
    expect(field).to_be_enabled()
    field.set_input_files({"name": name, "mimeType": kind, "buffer": data})
    page.get_by_label("What should the evaluator look for?").fill(words)
    page.get_by_role("button", name="Stage paper").click()
    _stage_status(page.locator("#paper-status"), "Scan cleared", data)
    page.get_by_role("button", name="Submit paper").click()
    expect(page.locator(".yours .words")).to_have_text([words], timeout=10_000)
    expect(page.locator("#paper-pages")).to_contain_text("simulated lead citations", timeout=10_000)
    return page.url.partition("#")[2]


def _scope(case, matter):
    return dict(account=case.account, matter=matter)


def _turn(case, matter):
    found = case.store.open(**_scope(case, matter))
    return found["turn_id"]


def _saved_state(case, matter):
    with case.kept._database.reading() as db:
        row = db.execute("SELECT changes,last_message,last_opened,seen FROM matter WHERE id=?", (matter,)).fetchone()
        turns = db.execute("SELECT state,calls,cost,hold,change FROM turn WHERE matter=? ORDER BY in_line", (matter,)).fetchall()
        entries = db.execute("SELECT count(*) FROM entry WHERE matter=?", (matter,)).fetchone()[0]
        steps = db.execute("SELECT count(*) FROM step WHERE matter=?", (matter,)).fetchone()[0]
    return tuple(row), [tuple(turn) for turn in turns], entries, steps


def _without_effects(case):
    from nm import records
    with records._book._database.reading() as db:
        assert db.execute("SELECT count(*) FROM outgoing").fetchone()[0] == 0


def _read_reply(case):
    lead = Scripted(in_order(SEARCH, hand_in(
        'The recorded witness said "I said the seventh." [D1.2]. The training law records the written requirement [P1].',
        form="full advice")))
    reviewer = Scripted(in_order(SEARCH, OPEN, decision("full")), identity="stand-in-review")
    work = Runner(case.store, Engine(case.store, lead, LibraryStandIn(case.store), Checks(case.store),
                                    GoOn(case.store), reviewer=reviewer), wait=0).next_work()
    assert work
    work.do()
    assert reviewer.given
    _without_effects(case)


@pytest.mark.browser
def test_s13_m6_reopen_question_and_exact_original_return(tmp_path):
    with temporary_cluster() as pg, _exercise(tmp_path, (AUDIO,), target=pg, media=Media(),
            media_revision="invented-audio-1", segment_seconds=1, overlap_ms=200) as case:
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": 390, "height": 844})
            matter = _upload(page, AUDIO, "REED-26-recording.wav", "audio/wav",
                             "REED-26. Compare the fifth and seventh spoken dates, without guessing the speaker.")
            _read_reply(case)
            expect(page.locator(".nms .reply")).to_contain_text("recorded witness", timeout=10_000)
            _type(page, "I still need to establish the reason for the attendance enquiry.")
            expect(page.locator(".yours .words")).to_have_text([
                "REED-26. Compare the fifth and seventh spoken dates, without guessing the speaker.",
                "I still need to establish the reason for the attendance enquiry."], timeout=15_000)
            turn = _turn(case, matter)
            # S13 fixture for a pre-existing checked question. S14 supplies the
            # actual H27 creation/answer gate; this is no browser mutation.
            def pending(db):
                number = case.kept._next_number(db, matter)
                case.kept._add_entry(db, matter, number, "question", "Please supply the written reasons for the enquiry.", turn)
            case.kept._database.write(pending)
            claimed = case.store.claim(account=case.account, turn=turn, worker=identifiers.new("job"), seconds=60)
            case.store.set(account=case.account, turn=turn, hold=claimed["hold"], state="paused", code="gateway.provider_temporary")
            before = _saved_state(case, matter)
            page.reload()
            expect(page.locator("#board")).to_contain_text("Questions awaiting an answer", timeout=10_000)
            expect(page.locator("#board")).to_contain_text("Please supply the written reasons")
            expect(page.locator("#board")).to_contain_text("Earlier saved work; later input needs review")
            expect(page.locator("#doing")).to_contain_text("AI service is busy")
            expect(page.locator(".yours .words")).to_have_count(2)
            cite = page.locator(".nms .reply .source").first
            cite.scroll_into_view_if_needed()
            cite.click()
            expect(page.locator("#reading-words")).to_contain_text("I said the seventh", timeout=10_000)
            player = page.get_by_label("Original recording interval 2")
            expect(player).to_be_visible()
            player.evaluate("player => player.play()")
            assert player.evaluate("player => player.duration") == 1
            expect(page.locator("#reading-original")).to_contain_text("6000 to 12000")
            _screenshot(page, "S13-A-original-recording")
            page.get_by_role("button", name="Close").click()
            expect(cite).to_be_focused()
            expect(page.locator("#reading")).to_be_hidden()
            expect(page.locator("#reading-original audio")).to_have_count(0)
            expect(page.locator("#doing")).to_contain_text("AI service is busy")
            law = page.locator(".nms .reply .source").nth(1)
            law.click()
            expect(page.locator("#reading-words")).to_contain_text("must be in writing", timeout=10_000)
            _screenshot(page, "S13-A-law-original")
            page.get_by_role("button", name="Close").click()
            expect(law).to_be_focused()
            open_board(page)
            page.get_by_role("button", name="Please supply the written reasons for the enquiry.").click()
            expect(page.locator(".nms").last).to_be_focused()
            _screenshot(page, "S13-A-pending-question-return")
            assert _saved_state(case, matter) == before
            assert not errors and all(url.startswith(address + "/") for url in asked)
            _without_effects(case)
            context.close()


@pytest.mark.browser
def test_s13_m2_reconnect_then_withdraw_discards_late_content_and_cursor(tmp_path):
    m2, _ = _matter_inputs()
    with temporary_cluster() as pg, _exercise(tmp_path, (m2,), target=pg) as case:
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u:u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            prompt = "OCHRE-14. The returned cheque and disputed part payment need investigation."
            matter = _upload(page, m2, "M2-Loom-14.pdf", "application/pdf", prompt)
            page.get_by_role("link", name="+ New matter").click()
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            _type(page, "REED-26. Unaffected attendance enquiry.")
            expect(page.locator(".yours .words")).to_have_text(["REED-26. Unaffected attendance enquiry."], timeout=10_000)
            control = page.url.partition("#")[2]
            page.get_by_role("link", name="+ New matter").click()
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            _type(page, "S13-PRIVATE-SIBLING. Invented sibling title.")
            expect(page.locator(".yours .words")).to_have_text(["S13-PRIVATE-SIBLING. Invented sibling title."], timeout=10_000)
            sibling = page.url.partition("#")[2]
            choose_matter(page, page.locator(f'#matters a[href="#{control}"]'))
            expect(page.locator(".yours .words")).to_have_text(["REED-26. Unaffected attendance enquiry."], timeout=10_000)
            expect_listed(page, page.locator(f'#matters a[href="#{sibling}"]'))
            # Freeze a different list parent while the authorised REED view
            # remains current. A delayed response contains its real title.
            stale_lists = []
            def hold_list(route):
                received = route.fetch()
                assert received.ok
                if not stale_lists:
                    assert sibling in [one["matter"] for one in received.json()["matters"]]
                    stale_lists.append((route, received))
                else:
                    route.fulfill(response=received)
            page.route("**/api/matters", hold_list)
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            for _ in range(150):
                if stale_lists:
                    break
                page.wait_for_timeout(50)
            assert len(stale_lists) == 1
            stale_position = stale_lists[0][1].json()["position"]
            case.kept._database.write(lambda db: db.execute("UPDATE matter SET state='deleted' WHERE id=?", (sibling,)))
            stale_lists[0][0].fulfill(response=stale_lists[0][1])
            page.unroute("**/api/matters")
            expect(page.locator("#matters")).not_to_contain_text("S13-PRIVATE-SIBLING")
            expect(page.locator(f'#matters a[href="#{sibling}"]')).to_have_count(0)
            expect_listed(page, page.locator(f'#matters a[href="#{control}"]'))
            expect(page.locator(".yours .words")).to_have_text(["REED-26. Unaffected attendance enquiry."])
            assert page.url.endswith("#"+control)
            assert page.evaluate("headers => fetch('/api/view?position=1', {headers}).then(response => response.json())", browser_private_headers(page))["position"] != stale_position
            _screenshot(page, "S13-B-stale-sibling-refused")
            choose_matter(page, page.locator(f'#matters a[href="#{matter}"]'))
            expect(page.locator(".yours .words")).to_have_text([prompt])
            # Observe actual protected fetch/SSE bytes. The network fixture
            # can break a reader and attempt an old queued frame, without
            # changing the application's authority or display decisions.
            page.add_init_script(r"""
                const nativeFetch = fetch.bind(window);
                window.s13streams = [];
                window.fetch = async (input, options) => {
                    const response = await nativeFetch(input, options);
                    const url = typeof input === 'string' ? input : input.url;
                    if (!url.includes('/progress?') || !response.ok) return response;
                    const reader = response.body.getReader(), decoder = new TextDecoder();
                    let pending = '', closed = false, controller;
                    const stream = {
                        get open() { return !closed; },
                        break() {
                            if (closed) return;
                            closed = true;
                            controller.error(Error('invented transport break'));
                            reader.cancel().catch(() => {});
                        },
                        inject(frame) {
                            if (closed) return false;
                            controller.enqueue(new TextEncoder().encode(frame + '\n\n'));
                            return true;
                        }
                    };
                    window.s13streams.push(stream);
                    const body = new ReadableStream({
                        start(one) { controller = one; },
                        async pull(one) {
                            try {
                                const next = await reader.read();
                                if (closed) return;
                                if (next.done) {
                                    if (window.s13HoldClosure && stream === window.s13StatusStream) return await new Promise(resolve => { stream.unblock = resolve; });
                                    closed = true; one.close(); return;
                                }
                                pending += decoder.decode(next.value, {stream: true});
                                for (let end = pending.indexOf('\n\n'); end >= 0; end = pending.indexOf('\n\n')) {
                                    const frame = pending.slice(0, end);
                                    pending = pending.slice(end + 2);
                                    const line = frame.split('\n').find(line => line.startsWith('data: '));
                                    if (line && frame.startsWith('id:')) {
                                        stream.lastFrame = frame; stream.lastMessage = line.slice(6);
                                        const news = JSON.parse(stream.lastMessage);
                                        if (window.s13HoldStatus && stream === window.s13StatusStream
                                                && news.state === 'waiting' && news.last > window.s13HoldAfter) {
                                            window.s13HoldStatus = false;
                                            window.s13HeldStatus = stream.lastMessage;
                                            window.s13HeldFrame = frame;
                                            continue;
                                        }
                                    }
                                    if (frame.startsWith('event: closed') && window.s13HoldClosure && stream === window.s13StatusStream) continue;
                                    one.enqueue(new TextEncoder().encode(frame + '\n\n'));
                                }
                            } catch (error) {
                                if (!closed) { closed = true; one.error(error); }
                            }
                        },
                        cancel(reason) { closed = true; stream.unblock?.(); return reader.cancel(reason); }
                    });
                    return new Response(body, {status: response.status, headers: response.headers});
                };
            """)
            page.reload()
            expect(page.locator(".yours .words")).to_have_text([prompt], timeout=15_000)
            assert page.url.endswith("#"+matter)
            for _ in range(150):
                if page.evaluate("() => window.s13streams?.length > 0"):
                    break
                page.wait_for_timeout(50)
            assert page.evaluate("() => window.s13streams?.length > 0")
            turn = _turn(case, matter)
            held = case.store.claim(account=case.account, turn=turn, worker=identifiers.new("job"), seconds=60)
            case.store.save_step(account=case.account, turn=turn, step=identifiers.step_name(turn,"lead",1),
                                 hold=held["hold"], request=identifiers.new("request"), state="started",
                                 line="Searching the law: private invented query and unchecked reasoning")
            expect(page.locator("#doing")).to_have_text("Searching the law")
            payload = page.evaluate("JSON.parse(window.s13streams[0].lastMessage)")
            assert isinstance(payload.pop("_nmDelivery"), str)
            assert set(payload) <= {"view", "last", "revision", "entry_last", "reset", "progress",
                                    "state", "control", "turn_change", "ahead", "told"}
            assert {"name", "entries", "turn_id", "working"}.isdisjoint(payload)
            assert "private invented query" not in json.dumps(payload) and "OCHRE-14" not in json.dumps(payload)
            old_cursor = payload["last"]
            page.get_by_role("button",name="Stop",exact=True).click()
            expect(page.locator("#progress")).to_have_attribute("data-state","stopped")
            expect(page.get_by_role("button",name="Continue",exact=True)).to_be_enabled()
            before = _saved_state(case,matter)
            # Read an old cursor through a real stream after Stop, not a
            # simulated status object. Closing it causes no queue side effect.
            stopped = page.evaluate(r"""async ({matter, cursor, headers}) => {
                const controller = new AbortController();
                const deadline = setTimeout(() => controller.abort(), 8000);
                try {
                    const response = await fetch('/api/matters/' + matter + '/progress?after=' + cursor,
                                                 {headers, signal: controller.signal});
                    if (!response.ok) throw Error('progress refused');
                    const reader = response.body.getReader(), decoder = new TextDecoder();
                    let pending = '';
                    for (;;) {
                        const next = await reader.read();
                        if (next.done) throw Error('no status');
                        pending += decoder.decode(next.value, {stream:true});
                        for (let end = pending.indexOf('\n\n'); end >= 0; end = pending.indexOf('\n\n')) {
                            const frame = pending.slice(0, end);
                            pending = pending.slice(end + 2);
                            if (!frame.startsWith('id:')) continue;
                            window.s13StoppedFrame = frame;
                            return JSON.parse(frame.split('\n').find(line => line.startsWith('data: ')).slice(6));
                        }
                    }
                } finally { clearTimeout(deadline); controller.abort(); }
            }""", {"matter":matter,"cursor":old_cursor,"headers":browser_private_headers(page)})
            assert isinstance(stopped.pop("_nmDelivery"), str)
            assert stopped["state"] == "stopped" and stopped["last"] > old_cursor
            assert _saved_state(case,matter) == before
            cursors = []
            page.on("request",lambda request: cursors.append(parse_qs(urlsplit(request.url).query).get("after",[None])[0])
                    if "/progress?" in request.url else None)
            page.evaluate("""() => {window.s13streams[0].break();}""")
            expect(page.locator("#board")).to_be_hidden()
            expect(page.locator("body")).not_to_contain_text("OCHRE-14")
            expect(page.locator(".yours .words")).to_have_text([prompt], timeout=12_000)
            expect(page.locator("#progress")).to_have_attribute("data-state","stopped")
            for _ in range(150):
                if page.evaluate("() => window.s13streams.length >= 3"):
                    break
                page.wait_for_timeout(50)
            assert page.evaluate("() => window.s13streams.length >= 3")
            assert str(stopped["last"]) in cursors
            assert _saved_state(case,matter) == before
            _screenshot(page, "S13-B-reconnected-stopped")

            # Hold a real authorized H65 response in transit while the old
            # board is rehydrating; then withdraw the parent in the fixture.
            delayed=[]
            def hold_read(route):
                received=route.fetch()
                assert received.ok
                delayed.append((route,received))
            page.route("**/api/matters/" + matter + "?after=0",hold_read)
            page.evaluate("""() => {window.s13streams.at(-1).break();}""")
            for _ in range(150):
                if delayed:
                    break
                page.wait_for_timeout(50)
            assert len(delayed)==1
            proof = delayed[0][0].request.headers["x-nm-view"]
            case.kept._database.write(lambda db: db.execute("UPDATE matter SET state='deleted' WHERE id=?",(matter,)))
            delayed[0][0].fulfill(response=delayed[0][1])
            page.unroute("**/api/matters/" + matter + "?after=0")
            expect(page.locator("#matter-name")).to_contain_text("could not be found", timeout=10_000)
            # The old reader cannot accept its real previously queued frame after cancellation.
            assert page.evaluate("window.s13streams[0].inject(window.s13StoppedFrame)") is False
            assert page.evaluate("""async ([matter, proof, headers]) => (await fetch('/api/matters/' + matter,
                 {headers: {...headers, 'x-nm-view': proof}})).status""",[matter,proof,browser_private_headers(page)])==404
            assert page.evaluate("""async ([matter, headers]) => (await fetch('/api/matters/' + matter + '/progress?after=0', {headers})).status""",[matter,browser_private_headers(page)])==404
            expect(page.locator("body")).not_to_contain_text("OCHRE-14")
            expect(page.locator("#board")).to_be_hidden()
            expect(page.locator("#turn-control")).to_be_hidden()
            expect(page.locator("#write")).to_be_hidden()
            assert page.title()=="Nyaymalaw"
            _screenshot(page,"S13-B-frozen-late-content-refused")
            choose_matter(page, page.locator(f'#matters a[href="#{control}"]'))
            expect(page.locator(".yours .words")).to_have_text(["REED-26. Unaffected attendance enquiry."], timeout=10_000)
            assert page.url.endswith("#"+control)
            _screenshot(page,"S13-B-unaffected")
            assert _saved_state(case,matter)==before
            # Scope-specific non-content identity and recent-matter fields.
            # Compare keys only; session and person proofs never enter logs.
            profile = page.evaluate("headers => fetch('/api/me', {headers}).then(response => response.json())", browser_private_headers(page))
            assert set(profile) <= {"signed_in", "page_value", "person", "contact_unconfirmed", "paper_evaluation", "email_enabled",
                                    "account", "caution_text", "deletion_enabled", "closure_enabled"}
            assert type(profile["deletion_enabled"]) is bool and type(profile["closure_enabled"]) is bool
            assert set(profile["account"]) == {"state", "revision", "name", "declaration", "qualification", "notices", "needs",
                                               "complete", "caution"}
            for notice in profile["account"]["notices"]:
                assert set(notice) == {"name", "title", "revision", "published", "summary", "accepted", "changed", "previous"}
                assert all(set(version) == {"revision", "published"} for version in notice["previous"])
            assert profile["signed_in"] is True
            listed = page.evaluate("headers => fetch('/api/matters', {headers}).then(response => response.json())", browser_private_headers(page))
            assert set(listed) == {"matters", "position"} and len(listed["position"]) == 64
            assert all(set(row) == {"matter", "name", "state", "last_message", "doing", "new_reply", "question_waiting"}
                       for row in listed["matters"])
            assert [row["matter"] for row in listed["matters"]] == [control]

            # No lead has begun legal work in this conversation, so no board stands beside it.
            expect(page.locator("#board")).to_be_hidden()
            begun(case.kept, control)
            # The archive here is a synthetic pre-existing state; S18 owns
            # the real inactivity and retention operation.
            case.kept._database.write(lambda db: db.execute("UPDATE matter SET state='archived' WHERE id=?", (control,)))
            archived = _saved_state(case, control)
            page.reload()
            expect(page.locator("#board")).to_contain_text("Archived matter")
            expect(page.locator(f'#matters a[href="#{control}"]')).to_contain_text("Archived")
            assert _saved_state(case, control) == archived
            _screenshot(page, "S13-B-archived-open")
            _type(page, "Please continue with this permitted enquiry.")
            expect(page.locator(".yours .words")).to_have_count(2)
            expect(page.locator("#board")).to_contain_text("Current matter")
            with case.kept._database.reading() as db:
                assert db.execute("SELECT state FROM matter WHERE id=?", (control,)).fetchone()[0] == "current"
            _screenshot(page, "S13-B-archive-reactivated")
            # Delay a real status change before the browser's subscriber.
            # Keep the former stream locally active even if the server closes
            # it, so the fresh scope comparison must prevent stale controls.
            page.get_by_role("button", name="Stop", exact=True).click()
            expect(page.get_by_role("button", name="Continue", exact=True)).to_be_enabled()
            stopped_control = case.store.open(**_scope(case, control))
            assert stopped_control["turn"] == "stopped"
            for _ in range(150):
                if page.evaluate("() => window.s13streams.at(-1)?.open === true"):
                    break
                page.wait_for_timeout(50)
            assert page.evaluate("() => window.s13streams.at(-1)?.open === true")
            page.evaluate("""after => {
                window.s13StatusStream = window.s13streams.at(-1);
                window.s13HoldAfter = after;
                window.s13HoldStatus = true; window.s13HoldClosure = true;
                window.s13SawStop = false;
                const button = document.getElementById('halt');
                window.s13Observer = new MutationObserver(() => {
                    if (!button.hidden && !button.disabled) window.s13SawStop = true;
                });
                window.s13Observer.observe(button, {attributes:true,childList:true,subtree:true,characterData:true});
            }""", stopped_control["last"])
            assert case.store.continue_(account=case.account, matter=control, request=identifiers.new("request"))["state"] == "waiting"
            continued = case.store.open(**_scope(case, control))
            # Poll through the browser's ordinary function evaluation. An
            # expression eval in a delayed waitForFunction poll is prohibited
            # by the candidate's actual Content Security Policy.
            for _ in range(150):
                if page.evaluate("() => window.s13HeldStatus !== undefined"):
                    break
                page.wait_for_timeout(50)
            assert page.evaluate("() => window.s13HeldStatus !== undefined")
            late = page.evaluate("JSON.parse(window.s13HeldStatus)")
            assert late["state"] == "waiting" and late["last"] == continued["last"] > stopped_control["last"]
            assert late["turn_change"] == continued["turn_change"] > stopped_control["turn_change"]
            assert page.evaluate("() => window.s13streams.at(-1) === window.s13StatusStream")
            case.kept._database.write(lambda db: db.execute("UPDATE matter SET state='deleted' WHERE id=?", (control,)))
            page.evaluate("""() => window.s13StatusStream.inject(window.s13HeldFrame)""")
            expect(page.locator("#matter-name")).to_contain_text("could not be found", timeout=10_000)
            expect(page.locator("#turn-control")).to_be_hidden()
            expect(page.locator("#board")).to_be_hidden()
            assert page.evaluate("window.s13SawStop") is False
            page.evaluate("window.s13Observer.disconnect()")
            _screenshot(page, "S13-B-late-active-control-refused")
            assert not errors and all(url.startswith(address+"/") for url in asked)
            _without_effects(case)
            context.close()
