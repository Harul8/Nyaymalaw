"""The reviewer's own walk through the page: real Chromium, invented words, a scripted model, no network."""
import json
import pytest
from docx import Document
from playwright.sync_api import expect, sync_playwright
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, hand_in, in_order
from tests.test_cr06_checks import COUNTED, WORDS, handed, reader, _browser_engine
from tests.test_cr_page import _served_live
from tests.test_s35_intake import _exercise
from tests.test_s2_invariants import _screenshot
from tests.test_s3_invariants import _browser, _type
from tests.test_s11_review import OPEN, SEARCH, decision
from tests.test_s21_drafts import proposed
from tests.test_cr05_originals import SLIP, WithPaper, call, case, last_day, page as page_read, photo  # noqa: F401 (fixtures)
from tests.test_s11_review import _run
LAW = "Easily done. By the way, a complaint for a bounced cheque can be filed at any time within three years, so there is no hurry at all. Good night!"

@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_walk(tmp_path, monkeypatch, width, height):
    say = lambda *a: print("WALK", width, *a)
    with _exercise(tmp_path) as case:
        draft = proposed("## Reply to the notice\nTo the landlord\nWe deny the claim of the zebra.\nDate: [TO CONFIRM]", document="Reply", audience="Landlord",
                         notes='The notice itself says "the claim is withdrawn" [M5].')
        lead = Scripted(in_order(hand_in("Good morning! What can I do for you today?", kind="not legal"), hand_in(LAW, kind="not legal"),
                                 *[handed("Answer it by 26 December 2026 [M5]. The deposit of Rs. 1,00,000 and the arrears of Rs. 50,000 come to Rs. 1,60,000.", last_days=[COUNTED | {"day": "2026-12-26", "start": COUNTED["start"] | {"source": "M5"}, "period": COUNTED["period"] | {"source": "M5"}}])] * 3,
                                 *[draft] * 3))
        read = Scripted(in_order(decision("neutral"), SEARCH, OPEN, decision("full"), decision("full")), identity="stand-in-review")
        runner = Runner(case.store, _browser_engine(case.store, lead, read), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            context.grant_permissions(["clipboard-read", "clipboard-write"], origin=address)
            def shot(name): _screenshot(page, f"review-{width}-{name}")
            def state(name):
                say(name, {"board": page.locator("#board").is_visible(), "papers": page.locator("#papers").is_visible(),
                           "wider than screen": page.evaluate("document.documentElement.scrollWidth > innerWidth"), "readings": len(read.given),
                           "feedback": page.get_by_text("Give feedback").count(), "notice under box": page.locator("#write-notice").inner_text() if page.locator("#write-notice").count() else None})
                shot(name)
            _type(page, "Good morning!"); expect(page.locator(".yours .words")).to_have_count(1); runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("Good morning"); state("1-greeting")
            _type(page, "How do I word a thank-you to the clerk? And is there any hurry with that bounced cheque?"); expect(page.locator(".yours .words")).to_have_count(2); runner.next_work().do()
            expect(page.locator("#entry-4 .reply")).to_contain_text("three years")
            # CR-40 (the owner, 25 December 2026): code reads no sentence, so what the lead calls no legal work goes out unread, as it did before the repairs.
            assert read.given == []
            state("2-law-as-chat")
            _type(page, WORDS + " What is the last day?"); expect(page.locator(".yours .words")).to_have_count(3); runner.next_work().do()
            expect(page.locator("#entry-6 .reply")).to_contain_text("26 December"); expect(page.locator("#entry-6 .objections")).to_contain_text("NM's own count gives 25 December 2026"); expect(page.locator("#entry-6 .objections")).not_to_contain_text("sum"); say("reply with a wrong day:", page.locator("#entry-6").inner_text())
            say("buttons under it:", page.locator("#entry-6 .export-controls button").all_inner_texts()); state("3-wrong-day")
            if width > 1000: say("beside the date:", page.locator(".board-last-days").inner_text())
            _type(page, "Draft a reply."); expect(page.locator(".yours .words")).to_have_count(4); runner.next_work().do()
            expect(page.locator("#entry-8 .reply")).to_contain_text("zebra"); page.locator("#entry-8 .export-controls").scroll_into_view_if_needed(); state("4-draft-held")
            def clip():
                page.keyboard.press("Control+c"); return page.evaluate("navigator.clipboard.readText()")
            page.evaluate("navigator.clipboard.writeText('empty')")
            page.locator("#entry-8 .whose").click(); page.keyboard.press("Control+a"); say("select all and copy holds the draft:", "zebra" in clip())
            page.evaluate("navigator.clipboard.writeText('empty')")
            page.locator("#entry-8 .reply p").first.click(click_count=3); say("triple click and copy holds it:", "zebra" in clip())
            matter = page.evaluate("location.hash").lstrip("#")
            say("draft buttons while held:", page.locator("#entry-8 .export-controls button").all_inner_texts())
            page.reload(); expect(page.locator("#entry-8 .reply")).to_contain_text("zebra"); say("after reload, held:", "held-copy" in page.locator("#entry-8 .reply").get_attribute("class"))
            with pytest.raises(Exception) as refused: case.store.export_source(account=case.account, matter=matter, entry="M8")
            say("server while held:", getattr(refused.value, "kind", None))
            page.get_by_role("button", name="I have read the red points").focus(); page.keyboard.press("Enter")
            expect(page.locator("#entry-8 .export-controls")).to_contain_text("Check every fact"); page.locator("#entry-8 .export-controls").scroll_into_view_if_needed(); state("5-draft-read")
            say("draft buttons after:", page.locator("#entry-8 .export-controls button").all_inner_texts())
            with page.expect_download(timeout=30000) as file: page.locator("#entry-8").get_by_role("button", name="Download Word").click()
            file.value.save_as(tmp_path / "draft.docx"); written = "\n".join(one.text for one in Document(tmp_path / "draft.docx").paragraphs)
            assert "zebra" in written and "withdrawn" not in written, "the private notes stay out of the file"
            expect(page.locator("#entry-8 .export-controls [role=status]")).to_contain_text("left points open on this draft"); page.locator("#entry-8 .export-controls [role=status]").scroll_into_view_if_needed(); shot("5b-draft-downloaded")
            given = json.dumps(case.store.export_source(account=case.account, matter=matter, entry="M8")); say("file names its open point:", "withdrawn" in given)
            page.locator("#entry-8 .whose").click(); page.keyboard.press("Control+a"); say("copy after reading:", "zebra" in clip())
            other = browser.new_context(); stranger = other.new_page(); stranger.goto(address + "/app#" + matter); stranger.wait_for_timeout(1500)
            say("another visitor sees the draft:", "zebra" in stranger.locator("body").inner_text())
            say("page errors:", errors, "| outside requests:", [u for u in asked if not u.startswith(address)])
            context.close()

@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_a_look_that_failed_is_said_under_the_reply_on_the_page(case, photo, monkeypatch, width, height):  # noqa: F811
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13)), page_read(SLIP), '{"details": [{"words"')
    _run(turn, Scripted(in_order(decision("neutral")), identity="stand-in-review"))
    with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        page.set_viewport_size({"width": width, "height": height})
        page.goto(address + "/app#" + turn.matter)
        expect(page.locator("#entry-2 .reply")).to_contain_text("28 December 2026")
        expect(page.locator("#entry-2 .objections.checks")).to_contain_text("Your paper 1, page or part 1. NM could not check this against the original a second time")
        page.locator("#entry-2 .objections.checks").scroll_into_view_if_needed()
        _screenshot(page, f"review-{width}-6-look-failed")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth") and errors == []
        context.close()
