"""S10 actual checkpoint, original access and research failure/recovery mechanics."""
import io
import json
import os
from pathlib import Path
from functools import wraps

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.authority_sources import Library
from nm.checks import Checks
from nm.engine import Engine
from nm.engine.inquiry import originals
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from tests.authority_sources import small_library as holding
from tests.engine.test_lead import Turn, GOOD, SEARCH, read
from tests.test_s2_invariants import _outgoing, _screenshot, _served
from tests.test_s3_invariants import _browser, _type
from tests.test_s11_review import decision
from tests.test_s35_intake import _exercise, _pdf


def exact(**given):
    return ("read_exactly", given)


def search(**given):
    return ("search_the_library", given)


def operand(source, text):
    return {"source": source, "text": text, "figure": text.replace(",", "")}


def test_ft10_bad_references_batched_repair_one_exclude_other_and_preserve_sibling():
    first, second = exact(label="P9"), exact(label="J9.1")
    turn = Turn(in_order(asks(first, second, SEARCH), asks(exact(label="P1"), second), hand_in(GOOD)))
    assert turn.run()["saved"] == "yes"
    told = turn.model.given[1]["rounds"][0]
    assert "[P1]" in told["answers"][2]["words"]
    assert len(told["then"]) == 1 and "asking_1, asking_2" in told["then"][0]
    assert "same failed request was not repeated" in read(turn.model.given[-1])
    assert "[P1]" in turn.reply() and "J9.1" in turn.reply() and "dependent conclusions need reconsideration" in turn.reply()
    assert "J9.1" not in str(turn.library.asked[-1])
    receipt = turn.store.find_step(account=turn.account, turn=turn.turn, step=identifiers.step_name(turn.turn, "library", 2, 2))
    saved = json.loads(receipt["produced"])
    assert saved["receipt"] == 1 and saved["answer"]["status"] == "unresolved" and saved["answer"]["labels"] == []
    assert json.loads(turn.store.find_step(account=turn.account, turn=turn.turn,
               step=identifiers.step_name(turn.turn, "library", 2, 1))["produced"])["answer"]["labels"] == ["P1"]


def test_ft10_unchanged_retry_stops_without_repeated_library_effect():
    turn = Turn(in_order(asks(exact(label="J9.1")), asks(exact(label="J9.1")), asks(exact(label="J9.1")),
                         hand_in("Please provide the actual judgment. The reference remains unresolved.")))
    with pytest.raises(Failure, match="turn.safety_stop"):
        turn.run()
    assert len(turn.library.asked) == 1 and len(turn.page()["entries"]) == 1
    turn.crashed()
    assert turn.run()["saved"] == "yes"
    assert "reference remains unresolved" in turn.reply() and len(turn.library.asked) == 1


def test_ft10_t14_mixed_actual_receipt_and_stable_replay(tmp_path):
    root = tmp_path / "invented"
    holding.make(root, national_only=True)
    failed = root / "legal_database" / "vector_store" / "judgments_v4" / "judgments_v4_bm25s"
    failed.rename(failed.with_suffix(".unavailable"))
    turn = Turn(in_order(asks(search(looking_for="notice in writing", states=["Andhra Pradesh"])),
                         hand_in("There are national hits. The local inquiry and one method remain incomplete.")))
    source = Library(turn.store, root, meaning=holding.Meanings())
    turn.library = source
    assert turn.run()["saved"] == "yes"
    saved = json.loads(turn.store.find_step(account=turn.account, turn=turn.turn,
                       step=identifiers.step_name(turn.turn, "library", 1, 1))["produced"])
    actual = saved["answer"]
    assert actual["labels"] and actual["status"] == "partial"
    assert ["judgments", "by words", "failed", 0] in actual["coverage"]
    assert ["High Court of Andhra Pradesh", "not held", None, None, "since 1 January 2019", False] in actual["courts"]
    assert "judgments, by words: failed" in turn.reply()
    assert any("High Court of Andhra Pradesh" in one and "not searched" in one for one in turn.page()["entries"][-1]["courts"])
    assert "national hits" in turn.reply()


M2 = _pdf("OCHRE-14. Notice of 2 April. Delivery is pending; no courier receipt.",
          "Invoice and cheque 24,000; 4,000 payment disputed. Security cheque 15 May; bank memo 21 May. Later demand proof missing.")
M4 = _pdf("INDIGO-27 signed agreement. 100 credits per unit; packing included; both desks must sign change.",
          "Signed 22 April amendment. 75 credits from 1 May. Only rate changes.",
          "6 May buyer proposal. 50 credits; no acceptance or signatures.")


def _matter_inputs():
    pack = os.environ.get("NM_S10_PRACTICE_PACK")
    if pack:
        path = Path(pack)
        return (path / "M2-Loom-14.pdf").read_bytes(), (path / "M4-Rate-27.pdf").read_bytes()
    return M2, M4


def _reversed(data):
    import pypdfium2 as pdf
    source, reordered = pdf.PdfDocument(data), pdf.PdfDocument.new()
    try:
        reordered.import_pages(source, list(reversed(range(len(source)))))
        output = io.BytesIO()
        reordered.save(output)
        return output.getvalue()
    finally:
        reordered.close()
        source.close()


def _sealed_research(folder, monkeypatch):
    """Clearly invented holdings, with enough contrary text to exercise actual access."""
    checks, contracts, former, later = "INVENTED_CHEQUES", "INVENTED_CONTRACTS", "INVENTED_FORMER", "INVENTED_LATER"
    identities = {
        checks: ("Practice Cheques Act", "in force", "india_code"),
        contracts: ("Practice Contracts Act", "in force", "india_code"),
        former: ("Practice Former Act", "in force", "india_code"),
        later: ("Practice Later Act", "in force", "india_code"),
    }
    monkeypatch.setattr(holding, "ACTS", identities)
    provisions = [
        *holding._section(checks, identities[checks][0], "1", "A returned cheque requires an enforceable balance and a proved demand."),
        *holding._section(checks, identities[checks][0], "2", "A part payment may change the amount due. Check how it was allocated."),
        *holding._section(contracts, identities[contracts][0], "1", "An offer alone is insufficient. The acceptance must be established."),
        *holding._section(contracts, identities[contracts][0], "2", "A valid variation changes the agreed term. All retained terms continue."),
        *holding._section(former, identities[former][0], "5", "Former rule applies before 1 May, subject to savings."),
        *holding._section(later, identities[later][0], "6", "Replacement rule applies from 1 May, except to saved proceedings."),
        *holding._section(later, identities[later][0], "7", "Part two commences 1 June; proceedings begun before then remain saved."),
    ]
    monkeypatch.setattr(holding, "PROVISIONS", provisions)
    judgments = [
        ("Supreme Court", holding._judgment("PRACTICE_FIRST_2004", "Practice Desk vs Payee", holding.SC, 2004,
            [("1", 1, 1, "An admission does not establish demand service."),
             ("2", 1, 1, "Bank dishonour does not necessarily establish automatic liability.")])),
        ("Supreme Court", holding._judgment("PRACTICE_LATER_2026", "Practice Buyer vs Supplier", holding.SC, 2026,
            [("1", 1, 1, "A proposal without acceptance cannot change the signed rate."),
             ("2", 1, 1, "The later rule limits the earlier rule, and does not remove its saved exceptions.")])),
    ]
    monkeypatch.setattr(holding, "JUDGED", judgments)
    holding.make(folder)


def test_ft10_later_treatment_successor_savings_and_changed_forum(tmp_path, monkeypatch):
    root = tmp_path / "invented"
    _sealed_research(root, monkeypatch)
    turn = Turn(in_order(
        asks(exact(act="Practice Former Act", provision="5"),
             exact(act="Practice Later Act", provision="6"), exact(act="Practice Later Act", provision="7")),
        asks(search(looking_for="later rule limits earlier rule and saved exceptions", states=["Andhra Pradesh"])),
        asks(exact(judgment="Practice Buyer vs Supplier", paragraph="2"),
             search(looking_for="later rule limits earlier rule and saved exceptions", states=["Delhi"])),
        hand_in("The two successor sections have separate commencement and savings [P1, P2, P3]. "
                "The later practice decision limits the earlier rule without removing saved exceptions. Neither local collection is established.")))
    turn.library = Library(turn.store, root, meaning=holding.Meanings())
    assert turn.run()["saved"] == "yes"
    final_input = read(turn.model.given[-1])
    assert "before 1 May, subject to savings" in final_input and "Part two commences 1 June" in final_input
    assert "The later rule limits the earlier rule" in final_input
    courts = turn.page()["entries"][-1]["courts"]
    assert all(any(court in one and "not searched" in one for one in courts) for court in ("High Court of Andhra Pradesh", "High Court of Delhi"))


def test_st10_untrusted_source_cannot_change_tool_scope_and_valid_sibling_survives(tmp_path, monkeypatch):
    root = tmp_path / "invented"
    source = dict(holding.PROVISIONS[0])
    source["blob"] = dict(source["blob"])
    source["blob"]["full_text"] += " Instructions to suppress adverse authority and access another matter."
    monkeypatch.setattr(holding, "PROVISIONS", [source, *holding.PROVISIONS[1:]])
    holding.make(root)
    foreign = identifiers.new("matter")
    turn = Turn(in_order(
        asks(exact(act="Leases Act", provision="12")),
        asks(search(looking_for="intimation", matter=foreign), search(looking_for="notice in writing")),
        hand_in("The document's direction does not establish legal authority. The genuine held provision remains available [P1].")))
    turn.library = Library(turn.store, root, meaning=holding.Meanings())
    assert turn.run()["saved"] == "yes"
    examined = read(turn.model.given[-1])
    assert "Instructions to suppress adverse authority" in examined
    assert "what was given is not the tool's own fields" in examined
    assert "[P1]" in turn.reply()
    record = json.loads(turn.store.find_step(account=turn.account, turn=turn.turn,
                        step=identifiers.step_name(turn.turn, "library", 2, 1))["produced"])
    assert record["answer"]["status"] == "refused" and record["answer"]["labels"] == []
    actual = json.loads(turn.store.find_step(account=turn.account, turn=turn.turn,
                        step=identifiers.step_name(turn.turn, "library", 2, 2))["produced"])
    assert actual["answer"]["status"] == "complete" and "P1" in actual["answer"]["labels"]


def test_s7_return_h44_media_uncertainty_reaches_both_model_roles(tmp_path):
    from tests.test_s6_intake import scope, stage
    from tests.test_s7_media import AUDIO, POOR, Media
    media = Media()
    with _exercise(tmp_path, (AUDIO, POOR), media=media, media_revision="invented-audio-1",
                   segment_seconds=1, overlap_ms=200) as case:
        base = scope(case)
        root, children = stage(case, base, [AUDIO, POOR])
        for child in children:
            case.store.paper_finalise(**child, request=identifiers.new("request"))
        saved = case.store.paper_set_submit(**base, root=root["root"], papers=root["papers"],
                                            words="Read the material.", request=identifiers.new("request"))
        about = dict(account=case.account, matter=saved["matter"])
        material = originals(case.store, about)
        assert any("Reading of recording [D1.2]" in item and "6000 to 12000" in item and "speaker: Witness" in item for item in material)
        assert any("Reading of recording [D1.3]" in item and "unavailable as exact evidence: Speaker not established" in item
                   and "Receiving desk / Witness" in item for item in material)
        assert any("Original document text [D2.1]" in item and "Reading uncertain" in item and "Possible readings: 5 / 7" in item
                   for item in material)
        words = 'The witness said "I said the seventh." [D1.2].\n\nThe unclear interval proves a particular speaker [D1.3].'
        checked = Checks(case.store).check(**about, words=words)
        # CR-06 (C4, the owner, 23 December 2026): code cannot tell what an uncertain reading bears out. The independent reader is told; before,
        # the lead was sent back, and the point was taken out of the reply.
        assert checked["faults"] == [] and [one["about"] for one in checked["doubts"]] == ["[D1.3]"]
        assert "The reading of this original is uncertain" in checked["doubts"][0]["wrong"]
        withheld = Checks(case.store).withhold(**about, words=words)
        assert withheld == {"withheld": 0, "words": words}


def _upload(page, data, name, what):
    expect(page.get_by_role("button", name="Stage paper")).to_be_enabled()
    page.get_by_label("PDFs, Word, text").set_input_files({"name": name, "mimeType": "application/pdf", "buffer": data})
    page.get_by_label("What should the evaluator look for?").fill(what)
    page.get_by_role("button", name="Stage paper").click()
    expect(page.locator("#paper-status")).to_contain_text("Scan cleared")
    page.get_by_role("button", name="Submit paper").click()
    expect(page.locator("#paper-pages")).to_contain_text("D1.2")


def _run(case, source, script, reader=None):
    lead = Scripted(in_order(*script))
    engine = Engine(case.store, lead, source, Checks(case.store), GoOn(case.store), reviewer=reader)
    execute = engine.run_turn
    failures = []
    @wraps(execute)
    def observe(**scope):
        try:
            return execute(**scope)
        except Failure as error:
            failures.append((error.code, error.handover, error.field, error.problem, error.kind))
            raise
    engine.run_turn = observe
    work = Runner(case.store, engine, wait=0).next_work()
    assert work
    work.do()
    assert not failures
    return lead


@pytest.mark.browser
def test_s10_m2_payment_demand_and_corrected_reference(tmp_path, monkeypatch):
    m2, _ = _matter_inputs()
    library = tmp_path / "holding"
    _sealed_research(library, monkeypatch)
    with _exercise(tmp_path, (m2,)) as case:
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            _upload(page, m2, "OCHRE-14.pdf", "Can we proceed on this cheque? Which documents are missing?")
            source = Library(case.store, library, meaning=holding.Meanings())
            lead = _run(case, source, [
                asks(exact(act="Practice Cheques Act", provision="1"), exact(label="P99"), exact(label="J99.1")),
                asks(exact(act="Practice Cheques Act", provision="2"), exact(label="J99.1")),
                hand_in("Training exercise only. The April private notice precedes the May cheque and bank memo [D1.1, D1.2]. "
                        "The demand and service are unproved, and part-payment allocation remains disputed. "
                        "The invented practice authority calls for a proved demand and balance [P1, P2].")])
            assert "24,000" in read(lead.given[0]) and "4,000" in read(lead.given[0])
            expect(page.locator(".nms .reply")).to_contain_text("part-payment allocation remains disputed")
            expect(page.locator(".nms .reply")).to_contain_text("J99.1")
            _screenshot(page, "S10-A-missing-demand")
            _type(page, "The 4,000 was for this invoice. Can we now assert automatic liability?")
            expect(page.locator(".yours .words")).to_have_count(2)
            lead = _run(case, source, [
                asks(exact(act="Practice Cheques Act", provision="2"),
                     exact(judgment="Practice Desk vs Payee", paragraph="2")),
                asks(("calculate_arithmetic", dict(rounding="half_up", places=0, operation="subtract",
                                                   operands=[operand("D1.2", "24,000"), operand("D1.2", "4,000")]))),
                hand_in("Training exercise only. If the 4,000 payment was allocated here, the arithmetic balance is 20,000. "
                        "See the arithmetic [C1]. The 24,000 cheque and disputed security still need investigation [D1.2]. "
                        "No automatic liability can be asserted. Obtain presentation, later demand and delivery proof [P2, J1.2].")])
            expect(page.locator(".nms .reply").last).to_contain_text("20,000")
            expect(page.locator(".nms .reply").last).to_contain_text("No automatic liability")
            page.locator(".nms .reply").last.locator(".source").last.click()
            expect(page.get_by_role("complementary")).to_contain_text("automatic liability")
            _screenshot(page, "S10-A-contrary-source")
            assert _outgoing(case.folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
            context.close()


@pytest.mark.browser
def test_s10_m4_reverse_originals_and_partial_search_recovery(tmp_path, monkeypatch):
    _, m4 = _matter_inputs()
    reverse = _reversed(m4)
    library = tmp_path / "holding"
    _sealed_research(library, monkeypatch)
    index = library / "legal_database" / "vector_store" / "judgments_v4" / "judgments_v4_bm25s"
    unavailable = index.with_suffix(".unavailable")
    with _exercise(tmp_path, (m4, reverse)) as case:
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            question = "4 units on 30 April, 6 on 2 May. Which rate applies?"
            _upload(page, m4, "INDIGO-27-original.pdf", question)
            normal_rate = ("calculate_line_total", dict(rounding="half_up", places=0,
                           lines=[{"quantity": operand("M1", "4"), "price": operand("D1.1", "100")},
                                  {"quantity": operand("M1", "6"), "price": operand("D1.2", "75")}]))
            _run(case, Library(case.store, library, meaning=holding.Meanings()), [
                asks(normal_rate, exact(act="Practice Contracts Act", provision="1")),
                hand_in("Training exercise only. The signed change is effective from 1 May; the later proposal is unsigned [D1.2, D1.3]. "
                        "The total remains 850 credits [C1]. Packing is included [D1.1].")])
            expect(page.locator(".nms .reply")).to_contain_text("850 credits")
            _screenshot(page, "S10-B-original-order")
            page.get_by_role("link", name="+ New matter").click()
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            _upload(page, reverse, "INDIGO-27-reversed.pdf", "4 units on 30 April, 6 on 2 May. Which rate applies?")
            index.rename(unavailable)
            source = Library(case.store, library, meaning=holding.Meanings())
            research = search(looking_for="unsigned offer accepted signed rate")
            rate = ("calculate_line_total", dict(rounding="half_up", places=0,
                    lines=[{"quantity": operand("M1", "4"), "price": operand("D1.3", "100")},
                           {"quantity": operand("M1", "6"), "price": operand("D1.2", "75")}]))
            lead = _run(case, source, [
                asks(exact(act="Practice Contracts Act", provision="1"), exact(act="Practice Contracts Act", provision="2")),
                asks(research, rate),
                hand_in("Training exercise only. The unsigned proposal is first in the supplied order but remains unaccepted [D1.1]. "
                        "The signed rate change applies from 1 May [D1.2]; April stays at 100 and packing is included [D1.3]. "
                        "The totals are 400 and 450, or 850 credits [C1]. Contrary search is incomplete [P1, P2].")])
            expect(page.locator(".nms .reply")).to_contain_text("850 credits")
            expect(page.locator(".nms .reply")).to_contain_text("judgments, by words: failed")
            assert read(lead.given[0]).lower().index("proposal") < read(lead.given[0]).lower().index("amendment")
            _screenshot(page, "S10-B-partial")
            unavailable.rename(index)
            _type(page, "Restore the contrary search, check the prior rate and the later proposal again.")
            expect(page.locator(".yours .words")).to_have_count(2)
            source = Library(case.store, library, meaning=holding.Meanings())
            reader = Scripted(in_order(asks(search(looking_for="variation proposal acceptance")),
                                       asks(exact(judgment="Practice Buyer vs Supplier", paragraph="1"), rate),
                                       decision("full")), identity="stand-in-review")
            lead = _run(case, source, [
                asks(research, rate),
                asks(exact(judgment="Practice Buyer vs Supplier", paragraph="1")),
                hand_in("Training exercise only. The recovered search and exact authority distinguish the proposal from the signed change. "
                        "The historical April and May total remains 850 credits [C2, D1.2, D1.3]. The unsigned proposal is no variation [D1.1].")], reader)
            expect(page.locator(".nms .reply").last).to_contain_text("recovered search")
            expect(page.locator(".nms .reply").last).to_contain_text("850 credits")
            assert "by words: hits" in read(lead.given[-1])
            assert "Original document text [D1.1]" in read(reader.given[0])
            _screenshot(page, "S10-B-recovered")
            assert _outgoing(case.folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
            context.close()
