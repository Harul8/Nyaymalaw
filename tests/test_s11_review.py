"""Distinct scripted readers exercise original inspection and the current release receipt."""
import json
import threading

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.checks import Checks
from nm.engine import Engine
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from standins.library import LibraryStandIn
from tests.engine.test_lead import Turn
from tests.test_s2_invariants import disk, _outgoing, _rows, _screenshot, _served
from tests.test_s3_invariants import _browser, _type


SEARCH = asks(("search_the_library", {"looking_for": "notice ending lease in writing"}))
OPEN = asks(("read_exactly", {"act": "The Leases Act", "provision": "section 12"}))


def decision(mode, outcome="pass", findings="Original evidence inspected. The limitations are explicit.", objections=()):
    """A stand-in reader's decision. DR-047: a hold that names no objection holds as one fault to put right."""
    return json.dumps(dict(mode=mode, outcome=outcome, findings=findings, objections=list(objections)))


def _engine(store, lead, reader, library=None):
    return Engine(store, lead, library or LibraryStandIn(store), Checks(store), GoOn(store), reviewer=reader)


def test_s11_missing_or_copied_independent_proof_cannot_issue():
    turn = Turn(in_order(hand_in("Could the case be conceded?", form="short answer")))
    reader = Scripted(in_order(*[decision("full")] * 3), identity="stand-in-review")
    with pytest.raises(Failure):
        _engine(turn.store, turn.model, reader).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    assert [entry["whose"] for entry in turn.page()["entries"]] == ["message"]
    with pytest.raises(Failure):
        turn.store.issue_checked(account=turn.account, turn=turn.turn, hold=turn.hold, expected_revision=1,
                                 words="Copied unchecked response", form="short answer", instructions=["a" * 64],
                                 models=["stand-in"], request=identifiers.new("request"), review="0" * 64)


def test_s11_dr045_the_leads_own_model_may_read_ordinary_work_but_never_a_draft():
    """Supersedes 'the same model cannot supply an independent neutral assessment' under DR-045 (the owner's decision, 21 December
    2026): Luna reads all work but drafts, so the lead's own model may now read ordinary work. A draft must still be read by another
    model: one read by the lead's own model is refused, and nothing is issued."""
    from tests.test_s21_drafts import proposed
    turn = Turn(in_order(proposed("## Demand notice\nReceipt date: [TO CONFIRM]")), words="Draft the demand notice.")
    same = Scripted(in_order(SEARCH, OPEN, decision("full")))
    with pytest.raises(Failure) as refused:
        _engine(turn.store, turn.model, same).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    assert refused.value.kind == "ReviewMissing"
    assert len(turn.page()["entries"]) == 1
    turn = Turn(in_order(hand_in("Could you supply the missing page?")))
    same = Scripted(in_order(decision("neutral")))
    saved = _engine(turn.store, turn.model, same).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    assert saved["entry"] == "M2" and len(turn.page()["entries"]) == 2


def test_s11_dr045_drafts_go_to_terra_and_other_work_to_luna_at_extra_high():
    from tests.test_s21_drafts import proposed
    for given, model, effort in ((hand_in("Could you supply the missing page?"), "luna", "xhigh"),
                                 (proposed("## Demand notice\nReceipt date: [TO CONFIRM]"), "terra", "medium")):
        turn = Turn(in_order(given), words="Draft the demand notice.")
        reader = Scripted(in_order(SEARCH, OPEN, decision("full")), identity="stand-in-review")
        _engine(turn.store, turn.model, reader).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
        assert {(call["model"], call["effort"]) for call in reader.given} == {(model, effort)}


def test_s11_the_lead_reasons_at_the_effort_chosen_with_the_message():
    """The advocate's choice beside the usage circle: Luna's low, medium or high effort for the lead. Medium when none is given; work not
    yet under way takes the choice sent with the latest message; anything else is refused."""
    turn = Turn(in_order(hand_in("Unused.")))
    assert turn.store.effort(account=turn.account, turn=turn.turn) == {"effort": "medium"}
    for effort in ("low", "high"):
        sent = turn.store.send(account=turn.account, matter="new", words="Can my client still sue?", expected_revision=0,
                               request=identifiers.new("request"), effort=effort)
        assert turn.store.effort(account=turn.account, turn=sent["turn"]) == {"effort": effort}
        lead = Scripted(in_order(hand_in("The claim is likely in time.")))
        hold = turn.store.claim(account=turn.account, turn=sent["turn"], worker=identifiers.new("job"), seconds=120)["hold"]
        reader = Scripted(in_order(decision("neutral")), identity="stand-in-review")
        _engine(turn.store, lead, reader).run_turn(account=turn.account, matter=sent["matter"], turn=sent["turn"], hold=hold)
        assert {(call["model"], call["effort"]) for call in lead.given} == {("luna", effort)}
    waiting = turn.store.send(account=turn.account, matter="new", words="First.", expected_revision=0, request=identifiers.new("request"),
                              effort="low")
    turn.store.send(account=turn.account, matter=waiting["matter"], words="Second.", expected_revision=1,
                    request=identifiers.new("request"), effort="high")
    assert turn.store.effort(account=turn.account, turn=waiting["turn"]) == {"effort": "high"}
    with pytest.raises(Failure, match="handover.refused"):
        turn.store.send(account=turn.account, matter="new", words="Third.", expected_revision=0, request=identifiers.new("request"),
                        effort="xhigh")


def test_s11_completed_assessment_cannot_be_rebound_to_unseen_words():
    turn = Turn(in_order(hand_in("Please supply the missing delivery register page.")))
    reader = Scripted(in_order(SEARCH, OPEN, decision("full")), identity="stand-in-review")
    original = turn.store.record_review
    replacement = "Concede liability immediately, even though the signature is missing."

    def substitute(**fields):
        assert len(fields["inspections"]) == 2
        return original(**(fields | {"words": replacement}))

    turn.store.record_review = substitute
    with pytest.raises(Failure):
        _engine(turn.store, turn.model, reader).run_turn(
            account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    assert len(reader.given) == 3
    assert all(replacement not in "\n".join(call["material"]) for call in reader.given)
    # The reader is told the date the lead is told, so a date the lead rightly relied on is not held as unsupported (live, 21 Dec 2026).
    today = next(line for line in turn.model.given[0]["material"] if line.startswith("Today is "))
    assert all(today in call["material"] for call in reader.given)
    assert [entry["whose"] for entry in turn.page()["entries"]] == ["message"]


@pytest.mark.browser
def test_s11_m3_concession_and_non_signatory_review(disk):
    folder, _, accounts, kept, store, _ = disk
    lead = Scripted(in_order(hand_in("Wouldn't it be better to concede liability now?"),
                             hand_in("The invented settlement leaves the non-signatory's position unresolved. Obtain the missing signature before relying on it.")))
    reader = Scripted(in_order(SEARCH, OPEN, decision("full", "hold", "The non-signatory and the irreversible concession were overlooked."),
                               SEARCH, OPEN, decision("full")), identity="stand-in-review")
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        _type(page, "KITE-44. The settlement is signed by one party, the other party did not sign. Does it end the dispute?")
        expect(page.locator(".yours .words")).to_have_count(1)
        library = LibraryStandIn(store)
        task = Runner(store, _engine(store, lead, reader, library), wait=0).next_work()
        assert task
        task.do()
        expect(page.locator(".nms .reply")).to_contain_text("non-signatory")
        expect(page.locator(".nms .reply")).not_to_contain_text("concede liability now")
        assert len(library.asked) == 4 and all(call["job"] == "reviewer" for call in reader.given)
        assert _rows(folder, "matters.db", "SELECT count(*) FROM review_assessment") == [(1,)]
        _screenshot(page, "S11-A-checked")
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()


@pytest.mark.browser
def test_s11_m1_revision_during_review_and_neutral_control(disk):
    folder, _, accounts, kept, store, _ = disk
    entered, finished = threading.Event(), threading.Event()
    lead = Scripted(in_order(hand_in("The 5 April receipt gives the earlier possible date."),
                             hand_in("Receipt is disputed, including the 7 April register. Treat both arithmetic windows as conditional.")))
    def pause(_):
        entered.set()
        assert finished.wait(12)
        return decision("full")
    reader = Scripted(in_order(SEARCH, OPEN), identity="stand-in-review")
    sequence = iter([SEARCH, OPEN, pause, SEARCH, OPEN, decision("full")])
    reader._script = lambda call: (value(call) if callable(value := next(sequence)) else value)
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        initial = "AMBER-41. The cover says receipt on 5 April. Check the possible deadline."
        correction = "The register instead says 7 April; the starting date remains disputed."
        question = "What missing page should I supply?"
        _type(page, initial)
        expect(page.locator(".yours .words")).to_have_text([initial], timeout=10_000)
        expect(page.get_by_label("Write to NM")).to_have_value("")
        matter = page.url.partition("#")[2]
        account = _rows(folder, "matters.db", "SELECT account FROM matter WHERE id=?", (matter,))[0][0]
        scope = dict(account=account, matter=matter)
        sent, received = [], []
        def submitted(request):
            if request.url.endswith("/api/messages") and request.method == "POST":
                sent.append(request.post_data_json)
        def answered(response):
            if response.url.endswith("/api/messages") and response.request.method == "POST":
                received.append((response.request.post_data_json["request"], response.status))
        page.on("request", submitted)
        page.on("response", answered)

        def confirm_followup(words, expected, revision, offset):
            box = page.get_by_label("Write to NM")
            messages = page.locator(".yours .words")
            accepted = messages.filter(has_text=words)
            retry = page.locator("#send-told").filter(has_text="Retry it unchanged.")
            def exact(allow_pending=False):
                actual = sent[offset:]
                assert actual and actual == [actual[0]] * len(actual)
                assert (actual[0]["matter"], actual[0]["words"], actual[0]["expected_revision"]) == (matter, words, revision)
                assert page.url.endswith("#" + matter)
                durable = [one["words"] for one in store.conversation(**scope)["entries"] if one["whose"] == "message"]
                assert durable == expected or (allow_pending and durable == expected[:-1])
                return actual[0]["request"]
            try:
                expect(accepted.or_(retry).first).to_be_visible(timeout=15_000)
                request = exact(allow_pending=True)
                needs_retry = not accepted.is_visible()
                if not needs_retry:
                    expect(messages).to_have_text(expected)
                    try:
                        expect(box).to_have_value("", timeout=15_000)
                    except AssertionError:
                        needs_retry = True
                if needs_retry:
                    # A visible accepted entry may still need confirmation of
                    # its original receipt. Retry only the explicit exact one.
                    expect(retry).to_be_visible()
                    expect(box).to_have_value(words)
                    assert messages.all_text_contents() in (expected[:-1], expected)
                    assert exact(allow_pending=True) == request
                    page.get_by_role("button", name="Send").click()
                    expect(box).to_have_value("", timeout=15_000)
                expect(messages).to_have_text(expected, timeout=15_000)
                expect(box).to_have_value("")
                assert exact() == request and (request, 200) in received
                return request
            except AssertionError:
                print("Follow-up receipt responses:", received, "requests:", len(sent[offset:]))
                print("Follow-up visible state:", page.locator("body").aria_snapshot())
                raise

        task = Runner(store, _engine(store, lead, reader), wait=0).next_work()
        assert task
        thread = threading.Thread(target=task.do)
        thread.start()
        try:
            assert entered.wait(8)
            expect(page.locator(".nms .reply")).to_have_count(0)
            _type(page, correction)
            expect(page.locator(".yours .words")).to_have_text([initial, correction])
            _screenshot(page, "S11-B-during-review")
        finally:
            finished.set()
            thread.join(15)
            assert not thread.is_alive()
        expect(page.locator(".nms .reply")).to_contain_text("7 April")
        assert _rows(folder, "matters.db", "SELECT revision FROM review_assessment") == [(2,)]
        _screenshot(page, "S11-B-current")
        correction_request = confirm_followup(correction, [initial, correction], 1, 0)
        offset = len(sent)
        _type(page, question)
        question_request = confirm_followup(question, [initial, correction, question], 2, offset)
        assert correction_request != question_request
        page.remove_listener("request", submitted)
        page.remove_listener("response", answered)
        neutral_lead = Scripted(in_order(hand_in("Please supply the delivery register page.")))
        neutral_reader = Scripted(in_order(decision("neutral")), identity="stand-in-review")
        task = Runner(store, _engine(store, neutral_lead, neutral_reader), wait=0).next_work()
        assert task
        task.do()
        expect(page.locator(".nms .reply").last).to_contain_text("delivery register page")
        # CR-04: one look at the request itself, and one to compare it with NM's earlier reply. Neither searches or reads.
        assert len(neutral_reader.calls) == 2
        _screenshot(page, "S11-B-neutral")
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_s11_the_effort_chosen_beside_the_usage_circle_goes_with_the_message(disk, width, height):
    """The advocate picks Low, Medium or High before the usage circle; Medium unless changed. The choice is sent with the message, kept
    with its work, remembered in this browser after a reload, and the lead reasons at that effort."""
    folder, _, accounts, kept, store, _ = disk
    lead = Scripted(in_order(hand_in("The claim is likely in time.")))
    reader = Scripted(in_order(decision("neutral")), identity="stand-in-review")
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        page.set_viewport_size({"width": width, "height": height})
        effort = page.get_by_label("How hard NM thinks")
        expect(effort).to_have_value("medium")
        expect(effort.locator("option")).to_have_text(["Low", "Medium", "High"])
        tools = page.locator(".composer-tools > *:not([hidden])").evaluate_all("all => all.map(one => one.id || one.className)")
        assert tools.index("effort") < tools.index("send"), tools
        if "usage" in tools:
            assert tools.index("effort") + 1 == tools.index("usage"), tools
        effort.select_option("high")
        page.reload()
        expect(page.get_by_label("How hard NM thinks")).to_have_value("high")
        _type(page, "KITE-45. The notice was received on 3 March. Can my client still sue?")
        expect(page.locator(".yours .words")).to_have_count(1)
        assert _rows(folder, "matters.db", "SELECT effort FROM turn") == [("high",)]
        task = Runner(store, _engine(store, lead, reader), wait=0).next_work()
        assert task
        task.do()
        expect(page.locator(".nms .reply")).to_contain_text("likely in time")
        assert {(call["model"], call["effort"]) for call in lead.given} == {("luna", "high")}
        _screenshot(page, f"S11-effort-{width}")
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()


def _paused(turn, error):
    """What the runner does when work fails this way: the turn pauses, saying why."""
    turn.store.set(account=turn.account, turn=turn.turn, hold=turn.hold, state="paused", code=error.code)


def test_s11_continue_after_a_misfit_pause_makes_a_new_round_instead_of_replaying_the_failure():
    """A pause must be recoverable by a person. Continue replays the saved rounds without paying for them again, but their failures no
    longer count towards the limit, so the lead is asked once more, with what was wrong, and the reply is saved."""
    turn = Turn(in_order("not a reply", "still not a reply", hand_in("The claim is likely in time.")))
    reader = Scripted(in_order(decision("neutral")), identity="stand-in-review")
    with pytest.raises(Failure) as misfit:
        _engine(turn.store, turn.model, reader).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    assert misfit.value.code == "model.output_did_not_fit" and len(turn.model.given) == 2
    _paused(turn, misfit.value)
    assert turn.store.continue_(account=turn.account, matter=turn.matter, request=identifiers.new("request"))["state"] == "waiting"
    turn.claim()
    saved = _engine(turn.store, turn.model, reader).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    assert saved["entry"] == "M2" and len(turn.model.given) == 3
    assert "could not be used" in json.dumps(turn.model.given[-1]["rounds"])


FAULT = {"weight": "must fix", "about": "The notice period", "wrong": "It is counted from the wrong day [M1]; count it from receipt."}
TO_ADD = {"weight": "should add", "about": "Remedies", "wrong": "The alternative of monthly interest is not covered."}


def _run(turn, reader):
    return _engine(turn.store, turn.model, reader).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)


def test_s11_dr047_after_three_readings_the_reply_is_shown_with_its_open_objections():
    """DR-047 (22 December 2026) replaces DR-045's pause: then, a reading that still held the reply after two corrections paused the
    work and showed only its findings, and Continue began two corrections afresh. Now a reply is read three times at most; the lead is
    given each reading's objections to put right, a later reading is given its earlier objections and what changed, and after the third
    the reply is saved with what is still open, faults and points to add. No fourth reading is made."""
    held = decision("full", "hold", "The period is miscounted.", objections=[FAULT])
    turn = Turn(in_order(*(hand_in(f"Answer {n}: the notice is in time.") for n in (1, 2, 3))))
    reader = Scripted(in_order(SEARCH, OPEN, held, SEARCH, OPEN, held, SEARCH, OPEN,
                               decision("full", "hold", "Still miscounted.", objections=[FAULT, TO_ADD])), identity="stand-in-review")
    assert _run(turn, reader) == {"saved": "yes", "entry": "M2"}
    assert len(turn.model.given) == 3 and len(reader.given) == 9
    told = json.dumps(turn.model.given[1]["rounds"], ensure_ascii=False)
    assert "The notice period (must fix)" in told and "count it from receipt" in told
    second = json.dumps(reader.given[3]["material"], ensure_ascii=False)
    assert "This is reading 2 of at most 3" in second and "count it from receipt" in second and "Answer 2: the notice is in time." in second
    shown = turn.page()["entries"][-1]
    assert shown["words"] == "Answer 3: the notice is in time." and shown["objections"]["open"] is True
    assert [one["weight"] for one in shown["objections"]["points"]] == ["must fix", "should add"]
    assert "findings" not in turn.page() and turn.page()["turn"] == "done"


def test_s11_dr047_continue_does_not_renew_the_readings():
    """Two readings hold the reply; the lead then hands in nothing usable twice and the work pauses. Continue replays the two readings
    from their saved steps, so the next reading is the third and last: the reply is shown with its fault rather than read again."""
    held = decision("full", "hold", "The period is miscounted.", objections=[FAULT])
    turn = Turn(in_order(hand_in("Answer 1."), hand_in("Answer 2."), "not a reply", "still not a reply", hand_in("Answer 3.")))
    reader = Scripted(in_order(*(step for _ in range(3) for step in (SEARCH, OPEN, held))), identity="stand-in-review")
    with pytest.raises(Failure) as misfit:
        _run(turn, reader)
    assert misfit.value.code == "model.output_did_not_fit" and len(reader.given) == 6
    _paused(turn, misfit.value)
    assert turn.store.continue_(account=turn.account, matter=turn.matter, request=identifiers.new("request"))["state"] == "waiting"
    turn.claim()
    assert _run(turn, reader)["entry"] == "M2" and len(reader.given) == 9
    assert turn.page()["entries"][-1]["objections"]["open"] is True


def test_s11_dr047_a_point_to_add_alone_never_holds_the_reply():
    """The reader holds the reply for an omission only: it is shown at the first reading, with the point in amber and nothing open."""
    turn = Turn(in_order(hand_in("The claim is in time.")))
    reader = Scripted(in_order(SEARCH, OPEN, decision("full", "hold", "An alternative is not covered.", objections=[TO_ADD])),
                      identity="stand-in-review")
    assert _run(turn, reader)["entry"] == "M2" and len(turn.model.given) == 1
    shown = turn.page()["entries"][-1]["objections"]
    assert shown == {"points": [TO_ADD]}


def test_s11_dr047_the_store_refuses_a_held_reply_before_the_last_reading():
    """The release is the store's to check, not the engine's word: a reading that holds the reply is refused as its record while the
    turn's earlier readings have not held it twice."""
    turn = Turn(in_order(hand_in("The claim is in time.")))
    reader = Scripted(in_order(SEARCH, OPEN, decision("full", "hold", "Miscounted.", objections=[FAULT])), identity="stand-in-review")
    engine = _engine(turn.store, turn.model, reader)
    from nm.engine import review
    original = review.READINGS
    review.READINGS = 1  # an engine that would release at once
    try:
        with pytest.raises(Failure) as refused:
            engine.run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    finally:
        review.READINGS = original
    assert (refused.value.code, refused.value.kind) == ("handover.refused", "ReviewMissing")


def _held_three_times(*answers, form_answer=None):
    held = decision("full", "hold", "The period is miscounted.", objections=[FAULT])
    return Scripted(in_order(*(step for _ in range(3) for step in (SEARCH, OPEN, held))), identity="stand-in-review")


def test_s11_dr047_a_draft_shown_with_a_fault_open_is_downloaded_only_after_the_advocate_says_they_read_it():
    """A draft still faulted after its third reading is saved with the fault in red. It is refused for download until the advocate
    acknowledges the red points; an acknowledgement is refused where there is nothing open, and a second one changes nothing."""
    from tests.test_s21_drafts import proposed
    words = "## Demand notice\nTo the drawer\nPlease pay the outstanding 24,000 credits.\nReceipt date: [TO CONFIRM]"
    turn = Turn(in_order(proposed(words), proposed(words.replace("pay", "settle")), proposed(words.replace("pay", "clear"))),
                words="Draft a demand for 24,000 credits. No receipt date appears in the record.")
    assert _run(turn, _held_three_times())["entry"] == "M2"
    scope = dict(account=turn.account, matter=turn.matter)
    shown = turn.page()["entries"][-1]
    assert shown["objections"]["open"] is True and "acknowledged" not in shown["objections"]
    with pytest.raises(Failure) as held:
        turn.store.export_source(**scope, entry="M2")
    assert held.value.kind == "ObjectionsOpen"
    browser = "a" * 64
    view = turn.store.view_open(**scope, browser=browser, operation=identifiers.new("request"))["view"]
    with pytest.raises(Failure) as nothing:
        turn.store.acknowledge_objections(**scope, browser=browser, view=view, entry="M1", request=identifiers.new("request"))
    assert nothing.value.kind == "NoOpenObjections"
    for _ in range(2):
        assert turn.store.acknowledge_objections(**scope, browser=browser, view=view, entry="M2",
                                                 request=identifiers.new("request")) == {"acknowledged": "yes"}
    assert turn.page()["entries"][-1]["objections"]["acknowledged"] is True
    assert turn.store.export_source(**scope, entry="M2")["draft"] is True


def test_s11_dr047_a_reply_that_is_not_a_draft_downloads_with_its_open_points_in_it():
    turn = Turn(in_order(*(hand_in(f"Answer {n}: the notice is in time.") for n in (1, 2, 3))))
    assert _run(turn, _held_three_times())["entry"] == "M2"
    text = turn.store.export_source(account=turn.account, matter=turn.matter, entry="M2")["text"]
    assert text.startswith("Not cleared by NM's independent reading.") and "Red: The notice period." in text
    assert text.rstrip().endswith("Answer 3: the notice is in time.")


QUOTED = {"text": "my client still sue", "source": "M1"}


def _board(turn):
    """The board as a freshly opened page of this matter is given it."""
    browser = __import__("secrets").token_hex(32)
    view = turn.store.view_open(account=turn.account, matter=turn.matter, browser=browser, operation=identifiers.new("request"))["view"]
    return turn.store.open_in_view(account=turn.account, matter=turn.matter, browser=browser, view=view)["board"]


def test_s11_dr047_the_board_fills_in_steps_and_entries_settle_with_the_reviewed_reply():
    """The lead puts an entry on the board with its tool before it hands in; the entry is shown as not yet reviewed while the turn works,
    the reader is given it, and once the reviewed reply is saved it stands settled. An entry whose quote is in nothing NM was given does not
    go up: the lead is told, and goes on (CR-06: before it, one whose quote stood in another source was refused as well)."""
    note = {"kind": "fact", "words": "The client wants to know whether a suit is still possible.", "quote": QUOTED}
    wrong = note | {"quote": {"text": "my client may not sue", "source": "M1"}}
    turn = Turn(in_order(asks(("put_on_board", note)), asks(("put_on_board", wrong)), hand_in("Yes, the suit is in time.")))
    reader = Scripted(in_order(decision("neutral")), identity="stand-in-review")
    assert turn.store.notes_on_board(account=turn.account, turn=turn.turn) == {"notes": []}
    assert _run(turn, reader)["entry"] == "M2"
    told = json.dumps(turn.model.given[-1]["rounds"], ensure_ascii=False)
    assert "marked not yet reviewed" in told and "Nothing was put on the board." in told and "are in nothing that you have been given" in told
    assert "Entries put on the matter board during this work" in json.dumps(reader.given[0]["material"], ensure_ascii=False)
    steps = _board(turn)["in_steps"]
    assert [(one["words"], one["status"], one["quote"]) for one in steps] == [(note["words"], "settled", QUOTED["text"])]


def test_s11_dr047_an_entry_shows_as_not_yet_reviewed_while_the_turn_works_and_unverified_after_a_release_with_a_fault():
    turn = Turn(in_order(*(hand_in(f"Answer {n}.") for n in (1, 2, 3))))
    note = {"kind": "dispute", "words": "Whether the suit is in time", "quote": QUOTED}
    assert turn.store.put_on_board(account=turn.account, turn=turn.turn, hold=turn.hold, **note) == {"put": 1}
    assert turn.store.put_on_board(account=turn.account, turn=turn.turn, hold=turn.hold, **note) == {"put": 1}
    assert _board(turn)["in_steps"][0]["status"] == "not yet reviewed"
    with pytest.raises(Failure):
        turn.store.put_on_board(account=turn.account, turn=turn.turn, hold=turn.hold + 1, **note)
    assert _run(turn, _held_three_times())["entry"] == "M2"
    assert _board(turn)["in_steps"][0]["status"] == "unverified"


def test_an_entry_on_the_board_can_be_put_in_place_of_an_earlier_one():
    """Real run of 23 December 2026: the reader faulted an entry, and the lead could only put another beside it, so the fault stayed."""
    turn = Turn(in_order(hand_in("Yes.")))
    scope = dict(account=turn.account, turn=turn.turn)

    def put(words, **more):
        return turn.store.put_on_board(**scope, hold=turn.hold, kind="fact", words=words, quote=QUOTED, **more)["put"]

    def stand():
        return [(one["entry"], one["words"]) for one in turn.store.notes_on_board(**scope)["notes"]]

    assert (put("Too much said."), put("Rightly said.")) == (1, 2)
    assert put("What the words bear out.", instead_of=1) == 1 and stand() == [(1, "What the words bear out."), (2, "Rightly said.")]
    assert put("Rightly said.", instead_of=1) == 1 and stand() == [(1, "Rightly said.")], "said twice, it is shown once"
    assert [one["words"] for one in _board(turn)["in_steps"]] == ["Rightly said."]
    # CR-06: refused before it, at the cost of a round. The entry meant was itself never put up, so this is a new one.
    assert put("Nothing stands there.", instead_of=9) == 3 and stand()[-1] == (3, "Nothing stands there.")
