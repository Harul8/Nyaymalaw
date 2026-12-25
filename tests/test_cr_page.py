"""What the page shows beside a conversation: nothing until the lead has taken something in it for legal work; on a reply: no feedback
button, downloads on a draft alone, what the reader raised below it, and no tint but on the advocate's own messages; and what NM is, once,
under the message box (the owner's words, 23 December 2026). With scripted models."""
import functools
import json

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from tests import test_s2_invariants
from tests.test_s11_review import FAULT, OPEN, SEARCH, TO_ADD, decision
from tests.test_s14_corrections import _engine
from tests.test_s2_invariants import _screenshot, _served
from tests.test_s21_drafts import proposed
from tests.test_s3_invariants import _browser, _type
from tests.test_s35_intake import NOTICE as PAPER, _exercise

GREETING = hand_in("Good morning! What can I do for you today?", kind="not legal")
UNCLEAR = hand_in("Happy to. What is it about?", kind="cannot tell if legal")


NOTICE = ("Nyaymalaw is built for advocates and it can make mistakes. Do not act on its advice or documents without a professional advocate's "
          "guidance.")


def _served_live(case, monkeypatch):
    monkeypatch.setattr(test_s2_invariants, "Parts", functools.partial(test_s2_invariants.Parts, papers_live=True))
    return _served(case.accounts, case.kept, case.store, paper_evaluator=lambda one: one == case.account)


def _alone(page):
    """The conversation and nothing beside it; a paper can still come with a message."""
    for part in ("#board", "#papers"):
        expect(page.locator(part)).to_be_hidden()
    _nothing_to_press_on(page)
    expect(page.locator("#attach")).to_be_visible()


def _nothing_to_press_on(page, *, but=0):
    """No reply asks for feedback, and none can be downloaded `but` this many drafts."""
    expect(page.get_by_role("button", name="Give feedback")).to_have_count(0)
    for download in ("Download Word", "Download PDF"):
        expect(page.get_by_role("button", name=download)).to_have_count(but)


def _parts(page, number):
    """What one of NM's replies is made of on the page, from the top."""
    return page.locator(f"#entry-{number} > *").evaluate_all("all => all.map(one => one.classList[0])")


#: Whatever stands on a colour of its own outside the advocate's messages, but for what is pressed or typed in.
TINTED = """() => [...document.querySelectorAll("body, #work, #work *, #board, #board *, #papers, #papers *, #reading, #recent")]
    .filter(one => one.getClientRects().length && !one.closest(".yours, button, input, select, textarea"))
    .map(one => [one.id || one.className || one.tagName, getComputedStyle(one).backgroundColor])
    .filter(([, colour]) => !["rgba(0, 0, 0, 0)", "rgb(255, 255, 255)"].includes(colour))"""

#: What in the chat area has a line round it or beside it, apart from a table's own and what can be pressed or typed in.
LINED = """() => [...document.querySelectorAll("#conversation, #conversation *, #progress, #progress *, #papers, #papers *, #work .told")]
    .filter(one => one.getClientRects().length && !one.closest("button, [role=button], input, select, textarea, td, th"))
    .filter(one => { const look = getComputedStyle(one);
                     return ["Top", "Right", "Bottom", "Left"].some(side => parseFloat(look[`border${side}Width`])) || look.boxShadow !== "none"; })
    .map(one => one.id || one.className || one.tagName)"""
#: What a page shows only now and then: a quotation, a point taken out, a pause with what the reading found, and a notice.
SELDOM = """() => {
    document.querySelector("#entry-2 .reply").insertAdjacentHTML("beforeend", "<blockquote>Words</blockquote><p><span class='withheld'>Words</span></p>");
    document.querySelector("#progress").dataset.state = "paused";
    for (const one of ["progress", "doing", "paused-findings", "connection"]) document.getElementById(one).hidden = false;
    for (const one of ["doing", "paused-findings-words", "connection"]) document.getElementById(one).textContent = "Words";
}"""


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_the_board_and_papers_begin_with_legal_work(tmp_path, monkeypatch, width, height):
    wide, seen = width > 1000, []
    with _exercise(tmp_path) as case:
        def lead(call):
            seen.append(call)
            if len(seen) < 3:
                return in_order(GREETING, UNCLEAR)(call) if len(seen) == 1 else UNCLEAR
            if len(seen) == 3:
                _alone(page)  # Nothing has judged the new message yet.
                return SEARCH
            # The lead has begun legal work: the page shows it at once, before there is any reply.
            expect(page.locator("#papers")).to_be_visible()
            if wide:
                expect(page.locator("#board")).to_be_visible()
            return hand_in("A notice sent by email will do [P1].", kind="specific request")

        reader = Scripted(in_order(decision("neutral")), identity="stand-in-review")
        runner = Runner(case.store, _engine(case.store, Scripted(lead), reader), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            _type(page, "Good morning!")
            expect(page.locator(".yours .words")).to_have_count(1)
            _alone(page)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("What can I do for you")
            _alone(page)
            _type(page, "I need some help.")
            expect(page.locator(".yours .words")).to_have_count(2)
            runner.next_work().do()
            expect(page.locator("#entry-4 .reply")).to_contain_text("What is it about")
            page.reload()
            expect(page.locator("#entry-4 .reply")).to_contain_text("What is it about")
            _alone(page)

            _type(page, "Can a notice ending a lease be sent by email?")
            expect(page.locator(".yours .words")).to_have_count(3)
            runner.next_work().do()
            for opened_again in (False, True):
                if opened_again:
                    page.reload()
                expect(page.locator("#entry-6 .reply")).to_contain_text("sent by email will do")
                expect(page.locator("#papers")).to_be_visible()
                _nothing_to_press_on(page)
                if wide:
                    expect(page.locator("#board")).to_contain_text("Can a notice ending a lease be sent by email?")

            page.get_by_role("link", name="New matter").click()
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            for part in ("#board", "#papers"):
                expect(page.locator(part)).to_be_hidden()
            assert not errors
            context.close()


@pytest.mark.browser
def test_they_begin_while_nm_still_works_even_where_it_looks_nothing_up(tmp_path, monkeypatch):
    with _exercise(tmp_path) as case:
        def reading(call):
            for part in ("#board", "#papers"):
                expect(page.locator(part)).to_be_visible()
            expect(page.locator(".nms")).to_have_count(0)
            return decision("neutral")

        lead = Scripted(in_order(hand_in("Which paper do you mean [M1]?", form="question", kind="nothing asked yet")))
        runner = Runner(case.store, _engine(case.store, lead, Scripted(reading, identity="stand-in-review")), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            _type(page, "Please see this notice.")
            expect(page.locator(".yours .words")).to_have_count(1)
            _alone(page)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("Which paper do you mean")
            assert not errors
            context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_a_draft_alone_can_be_downloaded_and_the_advocates_messages_alone_stand_on_a_tint(tmp_path, monkeypatch, width, height):
    with _exercise(tmp_path) as case:
        held = decision("neutral", "hold", "Two points.", [FAULT, TO_ADD | {"wrong": "The alternative of *monthly* interest is not covered."}])
        lead = Scripted(in_order(SEARCH, *[hand_in(f"Answer {n}: a notice sent by email will do.[P1]", kind="specific request") for n in (1, 2, 3)],
                                 proposed("## Notice\nTo the tenant\nDate: [TO CONFIRM]", document="Notice", audience="Tenant")))
        reader = Scripted(in_order(held, held, held, SEARCH, OPEN, decision("full")), identity="stand-in-review")
        runner = Runner(case.store, _engine(case.store, lead, reader), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            expect(page.get_by_text(NOTICE, exact=True)).to_be_visible()
            _type(page, "Can a notice ending a lease be sent by email?")
            expect(page.locator(".yours .words")).to_have_count(1)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("Answer 3: a notice sent by email will do. (")
            expect(page.locator("#entry-2 .objections ul.fault")).to_contain_text("count it from receipt")
            expect(page.locator("#entry-2 .objections ul.to-add")).to_have_text("Remedies. The alternative of monthly interest is not covered.")
            assert _parts(page, 2) == ["whose", "reply", "objections"]
            for kind, colour in (("fault", "--red"), ("to-add", "--amber")):   # every word of a point has its colour (DR-047)
                assert page.locator(f"#entry-2 .objections ul.{kind}").evaluate("""(list, colour) => { const like = document.createElement("i");
                    like.style.color = `var(${colour})`; list.after(like); const wanted = getComputedStyle(like).color; like.remove();
                    return [...list.querySelectorAll("*")].every(one => getComputedStyle(one).color === wanted); }""", colour)
            _nothing_to_press_on(page)
            _type(page, "Then draft it.")
            expect(page.locator(".yours .words")).to_have_count(2)
            runner.next_work().do()
            expect(page.locator("#entry-4 .reply")).to_contain_text("Date: [TO CONFIRM]")
            _nothing_to_press_on(page, but=1)
            expect(page.locator("#entry-4").get_by_role("button", name="Download Word")).to_be_visible()
            page.locator("#entry-2 .source").first.click()
            expect(page.locator("#reading")).to_be_visible()
            assert page.evaluate(TINTED) == []
            assert set(page.locator(".yours").evaluate_all("all => all.map(one => getComputedStyle(one).backgroundColor)")) == {"rgb(230, 238, 248)"}
            page.evaluate(SELDOM)
            assert page.evaluate(TINTED) == [] and page.evaluate(LINED) == []
            _screenshot(page, f"CR-white-{width}")
            # What NM is, once: below the box, in smaller letters than what is typed there, and gone where there is no box.
            notice = page.get_by_text(NOTICE, exact=True)
            expect(notice).to_have_count(1)
            assert notice.evaluate("""one => { const box = document.getElementById("write"), size = of => parseFloat(getComputedStyle(of).fontSize);
                return one.getBoundingClientRect().top >= box.getBoundingClientRect().bottom && size(one) < size(document.getElementById("words")); }""")
            if page.locator("#reading-close").is_visible():
                page.locator("#reading-close").click()
            page.get_by_role("button", name="Recent work").click()
            expect(notice).to_be_hidden()
            assert not errors
            context.close()


@pytest.mark.browser
def test_a_red_point_stands_below_its_draft_and_the_downloads_open_once_it_is_read(tmp_path, monkeypatch):
    with _exercise(tmp_path) as case:
        words, parts = "## Demand notice\nTo the drawer\nPlease pay 24,000 credits.\nDate: [TO CONFIRM]", ["whose", "reply", "objections", "export-controls"]
        lead = Scripted(in_order(*[proposed(words.replace("pay", verb)) for verb in ("pay", "settle", "clear")]))
        held = decision("full", "hold", "The period is miscounted.", [FAULT])
        reader = Scripted(in_order(*[SEARCH, OPEN, held] * 3), identity="stand-in-review")
        runner = Runner(case.store, _engine(case.store, lead, reader), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            _type(page, "Draft a demand for 24,000 credits. No date appears in the papers.")
            expect(page.locator(".yours .words")).to_have_count(1)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("Please clear 24,000 credits.")
            expect(page.locator("#entry-2 .objections ul.fault")).to_contain_text("count it from receipt")
            assert _parts(page, 2) == parts
            _nothing_to_press_on(page)
            page.get_by_role("button", name="I have read the red points").click()
            expect(page.get_by_role("button", name="Download Word")).to_be_visible()
            _nothing_to_press_on(page, but=1)
            assert _parts(page, 2) == parts
            assert not errors
            context.close()


@pytest.mark.browser
def test_nm_is_stopped_from_the_message_box_alone(tmp_path, monkeypatch):
    with _exercise(tmp_path) as case:
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            stop, box = page.get_by_role("button", name="Stop"), page.locator("#write")
            carry_on, words = page.get_by_role("button", name="Continue", exact=True), page.get_by_label("Write to NM")
            _type(page, "Can a notice ending a lease be sent by email?")
            for _ in range(2):
                expect(page.locator("#progress")).to_have_attribute("data-state", "waiting")
                expect(stop).to_have_count(1)
                expect(box.locator(stop)).to_be_enabled()
                expect(page.locator("#progress button")).to_be_hidden()
                # Words in the box make the button Send; once they are taken out it stops the work again.
                words.fill("One thing more.")
                expect(stop).to_have_count(0)
                expect(box.get_by_role("button", name="Send")).to_be_enabled()
                words.fill("")
                stop.click()
                expect(page.locator("#progress")).to_have_attribute("data-state", "stopped")
                expect(box.get_by_role("button", name="Send")).to_be_visible()
                expect(stop).to_have_count(0)
                expect(page.locator("#progress").locator(carry_on)).to_be_enabled()
                carry_on.click()
            assert not errors
            context.close()


@pytest.mark.browser
def test_a_paper_waits_in_the_box_of_the_matter_it_was_attached_in(tmp_path, monkeypatch):
    """As the words typed there do. A paper picked for one client is never sent in another client's matter (FR-101)."""
    with _exercise(tmp_path) as case:
        runner = Runner(case.store, _engine(case.store, Scripted(in_order(GREETING)), Scripted(in_order(), identity="stand-in-review")), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            box, waiting, sent = page.get_by_label("Write to NM"), page.locator("#attached li span"), page.locator(".yours .words")

            def attach(words):
                page.locator("#attach-file").set_input_files({"name": "Notice.pdf", "mimeType": "application/pdf", "buffer": PAPER})
                expect(waiting).to_have_text(["Notice.pdf"])
                box.fill(words)

            def new_matter():
                page.get_by_role("link", name="New matter").click()
                expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
                expect(waiting).to_have_count(0)
                expect(box).to_have_value("")

            _type(page, "Good morning!")
            expect(sent).to_have_count(1)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("What can I do for you")
            attach("Here is the notice.")
            new_matter()
            page.go_back()
            expect(waiting).to_have_text(["Notice.pdf"])
            expect(box).to_have_value("Here is the notice.")
            page.get_by_role("button", name="Send").click()
            expect(sent).to_have_text(["Good morning!", "Here is the notice."], timeout=20_000)
            expect(waiting).to_have_count(0)
            new_matter()
            attach("Please read this one.")
            page.get_by_role("button", name="Send").click()
            expect(sent).to_have_text(["Please read this one."], timeout=20_000)
            new_matter()
            assert not errors
            context.close()


@pytest.mark.browser
def test_a_matter_opens_again_whatever_law_a_later_reply_names_for_what_it_changes(tmp_path, monkeypatch):
    """The law was read for the earlier reply alone. That kept the page from opening from then on."""
    because = {"entry": "M2", "state": "changed", "reason": "It took the notice as served, and the Act asks for writing [P1].", "action": "Serve it.", "priority": 1}
    with _exercise(tmp_path) as case:
        lead = Scripted(in_order(SEARCH, hand_in("The notice was good [P1].", kind="specific request"),
                                 json.dumps(json.loads(hand_in("Then the notice was not good [M3].", kind="specific request")) |
                                            {"projection": {"comparison": [because]}, "lines": [{"source": "M3", "text": "It was never served."},
                                             # CR-40: the law was read for the earlier reply, and its line is given again.
                                             {"source": "P1", "text": "must be in writing"}]})))
        reader = Scripted(in_order(decision("neutral"), asks(("search_the_library", {"looking_for": "sale land years"})),
                                   asks(("read_exactly", {"act": "The Periods Act", "provision": "Article 54"})), decision("full"), decision("full")),
                          identity="stand-in-review")
        runner = Runner(case.store, _engine(case.store, lead, reader), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            for place, words, answer in ((2, "Was the notice good?", "The notice was good"), (4, "It was never served.", "Then the notice was not good")):
                _type(page, words)
                expect(page.locator(".yours .words")).to_have_count(place // 2)
                runner.next_work().do()
                expect(page.locator(f"#entry-{place} .reply")).to_contain_text(answer)
            page.reload()
            expect(page.locator("#entry-4 .reply")).to_contain_text("Then the notice was not good")
            expect(page.locator("#entry-2 .historical-work")).to_contain_text("current use held")
            standing = page.locator("#current-standing")
            expect(standing).to_contain_text("the Act asks for writing")
            expect(standing.locator("summary").last).to_have_text("Read original · The Leases Act, 1901, section 12")
            assert not errors
            context.close()
