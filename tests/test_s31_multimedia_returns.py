"""S31 practice mechanics: UJ8's FIR and recording, UJ14's consultation inputs.

The image and recording containers are locally invented. Reading, translation
and legal judgment are scripted. The browser exercises actual original
opening, clarification, citations, checked release and re-entry.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.paper_reader import MediaReading, TranslationReading, _clean_png
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, hand_in, in_order
from tests.test_s11_review import _engine, decision
from tests.test_s15_translation import HINDI, Readings, _script_image
from tests.test_s2_invariants import _outgoing, _screenshot, _served
from tests.test_s3_invariants import _browser
from tests.test_s7_media import AUDIO, RATE
from tests.test_s21_drafts import reviewed
from tests.test_s35_intake import _digest, _exercise, _pdf, _stage_status
from tests.test_s46_tasks import checked_followup
from tests.recent_work import open_board


SIZES = [(1280, 800), (390, 844)]
FIR = "प्रथम सूचना रिपोर्ट। नाम री?ा। शिकायत में पाँच जून की उपस्थिति है।"
FIR_ENGLISH = "First information report. Name uncertain. The complaint records attendance on 5 June."
INSURER = "CORAL-82 photograph: insurer worksheet has no itemised calculation."
VOICE = (
    "The family thinks the rider was 34.",
    "We thought 24,000 was the monthly take-home pay.",
    "The insurer's single figure has not been explained.",
    "The family has no dependency documents yet.",
)


def _submit(page, files, words):
    status = page.locator("#paper-status")
    stage = page.get_by_role("button", name="Stage paper")
    expect(stage).to_be_enabled()
    page.get_by_label("Approved PDF papers").set_input_files([
        {"name": name, "mimeType": kind, "buffer": data} for name, kind, data in files
    ])
    page.get_by_label("What should the evaluator look for?").fill(words)
    stage.click()
    _stage_status(status, "Scan cleared", *(data for _, _, data in files))
    page.get_by_role("button", name="Submit paper").click()
    expect(page.locator(".yours .words")).to_have_text([words], timeout=15000)
    matter = page.url.partition("#")[2]
    assert matter
    return matter


def _open_original(page, name):
    opened = page.get_by_role("button", name=name, exact=True)
    retry = page.get_by_role("button", name="Retry original pages")
    expect(opened.or_(retry)).to_be_visible(timeout=15000)
    if retry.is_visible():
        expect(page.locator("#paper-pages")).to_contain_text("Access to the original pages could not be confirmed.")
        expect(page.locator("#paper-pages blockquote")).to_have_count(0)
        retry.click()
        expect(opened).to_be_visible(timeout=10000)
    opened.click()
    # Each paper has its own reading panel following its page/interval buttons.
    return opened.locator("xpath=following-sibling::div[@class='original-reading'][1]")


def _work(case, words, form="full advice"):
    lead = Scripted(in_order(hand_in(words, form=form)))
    reader = (Scripted(in_order(decision("neutral")), identity="stand-in-review")
              if form == "question" else reviewed(decision("full")))
    task = Runner(case.store, _engine(case.store, lead, reader), wait=0).next_work()
    assert task is not None
    task.do()
    assert lead.given and reader.given
    return "\n".join(text for call in lead.given for text in call["material"])


@pytest.mark.browser
@pytest.mark.parametrize("width,height", SIZES)
def test_uj8_m6_fir_recording_names_and_clarification(tmp_path, width, height):
    with sync_playwright() as play, play.chromium.launch() as browser:
        fir = _script_image(browser, FIR)
        clean = _clean_png(fir)
        recording = Readings()
        seen = []

        def media(position, data):
            seen.append((position.kind, position.digest))
            if position.kind == "image":
                assert data == clean and position.digest == _digest(clean)
                return MediaReading(FIR, "uncertain", "Name not established",
                                    alternatives=("रीना", "रीमा"),
                                    translation=TranslationReading("hi", FIR_ENGLISH, "uncertain",
                                                                   "Two possible names", ("Reena", "Reema")))
            return recording(position, data)

        with _exercise(tmp_path, (fir, AUDIO), media=media, media_revision="invented-s31-language",
                       segment_seconds=1, overlap_ms=200) as case:
            with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address:
                context, page, asked, errors = _browser(browser, address)
                page.set_viewport_size({"width": width, "height": height})
                files = (("Invented-FIR.png", "image/png", fir), ("Invented-voice.wav", "audio/wav", AUDIO))
                matter = _submit(page, files, "REED-26. Read the FIR and voice note; establish the name and what can be checked before tomorrow.")
                scope = dict(account=case.account, matter=matter)
                original = _open_original(page, "Open page 1 · D1.1")
                expect(original).to_contain_text(FIR)
                expect(original).to_contain_text("NM translation")
                expect(original).to_contain_text("Reena / Reema")
                expect(page.get_by_alt_text("Original page 1")).to_be_visible()
                _screenshot(page, f"S31-UJ8-original-FIR-{width}")

                original = _open_original(page, "Open interval 1 · D2.1")
                expect(original).to_contain_text(HINDI)
                expect(original).to_contain_text("NM translation")
                expect(original).to_contain_text("I went on 5 June.")
                player = page.get_by_label("Original recording interval 1")
                expect(player).to_be_visible()
                player.evaluate("el => el.play()")
                assert player.evaluate("el => el.duration") == 1
                player.evaluate("el => el.pause()")
                _screenshot(page, f"S31-UJ8-original-recording-{width}")
                assert ("image", _digest(clean)) in seen and ("audio", _digest(AUDIO)) in seen
                material = _work(case, "The NM translation leaves the name uncertain [D1.1]. "
                                 "The NM translation of the recording reports a visit on 5 June [D2.1]. "
                                 "Is the person Reena or Reema, and does the recording refer to that person?", "question")
                assert FIR in material and HINDI in material
                open_board(page)
                expect(page.get_by_role("button", name="Answer this question")).to_be_visible(timeout=15000)
                page.get_by_role("button", name="Answer this question").click()
                checked_followup(page, case, scope, "The name is Reema. The speaker is the person who attended the desk.", 2)
                entries = case.store.conversation(**scope)["entries"]
                assert entries[-2]["whose"] == "question" and entries[-1]["answers"] == entries[-2]["label"]
                answer = entries[-1]["label"]
                _work(case, f"The advocate confirms Reema and the speaker [{answer}]. The original FIR name remains uncertain "
                      "[D1.1]; the NM translation of the recorded visit is 5 June [D2.1]. Obtain the actual attendance notice "
                      "and verify current custody before relying on any further procedural conclusion.")
                expect(page.locator(".nms .reply").last).to_contain_text("Obtain the actual attendance notice", timeout=15000)
                page.reload()
                expect(page.locator(".nms .reply").last).to_contain_text("The advocate confirms Reema", timeout=15000)
                _screenshot(page, f"S31-UJ8-clarified-{width}")
                assert _outgoing(case.folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
                context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", SIZES)
def test_uj14_m7_consultation_account_photograph_and_voice_note(tmp_path, width, height):
    pack = os.environ.get("NM_S31_PRACTICE_PACK")
    paper = ((Path(pack) / "M7-Transit-82.pdf").read_bytes() if pack else
             _pdf("CORAL-82: family says 34; service record suggests 36; liability disputed.",
                  "Income 30,000; deposits 24,000. Wage and dependency proofs missing."))
    with sync_playwright() as play, play.chromium.launch() as browser:
        photograph = _script_image(browser, INSURER)
        clean = _clean_png(photograph)
        seen = []

        def media(position, data):
            seen.append((position.kind, position.digest))
            if position.kind == "image":
                assert data == clean and position.digest == _digest(clean)
                return MediaReading(INSURER, "read")
            assert position.kind == "audio" and position.digest == _digest(AUDIO)
            first, last = position.start // RATE, (position.end - 1) // RATE
            return MediaReading(" ".join(VOICE[first:last + 1]), "read", speaker="client")

        with _exercise(tmp_path, (paper, photograph, AUDIO), media=media, media_revision="invented-s31-consultation",
                       segment_seconds=1, overlap_ms=200) as case:
            with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address:
                context, page, asked, errors = _browser(browser, address)
                page.set_viewport_size({"width": width, "height": height})
                files = (("M7-Transit-82.pdf", "application/pdf", paper),
                         ("Insurer-invented-photo.png", "image/png", photograph),
                         ("Client-invented-voice.wav", "audio/wav", AUDIO))
                matter = _submit(page, files, "CORAL-82. Before my first client meeting, compare the client's account "
                                 "(age 34, income all proved, liability settled and insurer's total final) with the papers, photograph and recording.")
                scope = dict(account=case.account, matter=matter)
                original = _open_original(page, "Open page 1 · D2.1")
                expect(original).to_contain_text(INSURER)
                expect(page.get_by_alt_text("Original page 1")).to_be_visible()
                original = _open_original(page, "Open interval 2 · D3.2")
                expect(original).to_contain_text(VOICE[1])
                expect(page.get_by_label("Original recording interval 2")).to_be_visible()
                _screenshot(page, f"S31-UJ14-client-original-{width}")
                material = _work(case, "Priority 1: verify disputed liability and any insurer deadline [D1.1]. "
                                 "Ask for the birth record: the family says 34 [D3.1], service record suggests 36 [D1.1]. "
                                 "Priority 2: obtain the wage breakdown; deposits of 24,000 do not establish earnings of 30,000 "
                                 "[D1.1, D3.2]. The insurer worksheet lacks a calculation [D2.1]. Priority 3: obtain dependency "
                                 "and policy records [D1.1, D3.4]. Decide with the client what to establish and how to respond to "
                                 "the unverified insurer calculation. No award calculated.", "full advice")
                assert "service record suggests 36" in material and INSURER in material and VOICE[1] in material
                assert ("image", _digest(clean)) in seen and ("audio", _digest(AUDIO)) in seen
                reply = page.locator(".nms .reply").last
                expect(reply).to_contain_text("Ask for the birth record", timeout=15000)
                expect(reply).to_contain_text("No award calculated")
                _screenshot(page, f"S31-UJ14-agenda-{width}")

                checked_followup(page, case, scope, "Certified birth record gives age 36. The client confirms 24,000 was net pay. "
                                 "Reorder the consultation agenda and identify what the client must decide.", 2)
                _work(case, "Age 36 is reported in the certified birth record by the advocate [M3]. "
                      "Priority 1: verify the actual insurer deadline and disputed liability [D1.1]. "
                      "Priority 2: request gross pay and deductions; 24,000 is reported net pay, not a proven gross wage [M3]. "
                      "Priority 3: gather dependency and policy evidence. Agree the next steps with the client before relying on "
                      "the insurer's single figure. No award calculated.")
                expect(page.locator(".nms .reply").last).to_contain_text("request gross pay and deductions", timeout=15000)
                page.reload()
                expect(page.locator(".nms .reply").last).to_contain_text("No award calculated", timeout=15000)
                expect(page.locator(".nms .reply").first).to_contain_text("Ask for the birth record")
                _screenshot(page, f"S31-UJ14-reordered-agenda-{width}")
                assert _outgoing(case.folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
                context.close()
