"""S16 exact supplied versions, independently assessed reliance and browser paths."""
import os
import json
import io
from contextlib import nullcontext
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.authority_sources import Library
from nm.checks import Checks
from nm.engine import Engine
from nm.paper_reader import MediaReading
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from tests.authority_sources import small_library as holding
from tests.pg_rehearsal import temporary_cluster
from tests.test_s2_invariants import _outgoing, _screenshot, _served
from tests.test_s3_invariants import _browser, _type
from tests.test_s10_research import exact, search
from tests.test_s11_review import decision
from tests.test_s35_intake import _append, _digest, _exercise, _pdf, _request, _start, _stage_status
from tests.recent_work import open_board


M5 = _pdf("Practice order. TEST SEAL. The desk must preserve the original register.",
          "Private memo. I think the register need not be produced.")
M9 = _pdf("OAK-31 inventory: seizure on 3 January. Chassis 31; alleged number 13.",
          "Registration copy. No judicial release order is attached.")
MIXED = _pdf("Practice order. TEST SEAL. Preserve the original.",
             "Private memo. The register need not be produced.",
             "Continuation of the practice order. Produce it on 14 April.")
REPLACEMENT = _pdf("Practice order. The desk must preserve the original register.",
                   "Private memo. No mark or signature on this replacement copy.")
INSTRUMENT = "SLATE-63 practice order"
SEARCH = search(looking_for="practice order court later treatment and preservation")


def _pack():
    pack = os.environ.get("NM_S16_PRACTICE_PACK")
    if pack:
        root = Path(pack)
        return (root / "M5-Record-63.pdf").read_bytes(), (root / "M9-Van-31.pdf").read_bytes()
    return M5, M9


def _verified_pack_reader(m5):
    if _digest(m5) != "3053830203477a5579b201f6f132ee481d6f09d2b80918f57258d17e86f242cb":
        return {}
    # These are the visible transcriptions of the two invented practice
    # pages, verified against their exact rendered images. The seal overlaps
    # a graphic path, so the native plain-text route correctly holds it.
    transcriptions = {
        "c42f654a3febc6f1a00ad9717345f08842597d37e1036a7cf632ebdf547a8db0":
            "SYNTHETIC DOCUMENT / TRAINING ONLY PRACTICE PANEL / 63\nPractice order\n"
            "Fictional Sample Panel / Exercise 63 09 APR 2026\nDirection on records\n1. Direction\n"
            "The receiving desk must preserve the original register and produce it at the next sitting on 14 April 2026.\n"
            "2. Disputed date\nThe courier's delivery date is disputed. The panel makes no finding about the actual date of receipt.\n"
            "3. Confidentiality\nThe identity of Witness Q and details that would identify this witness must be omitted from material "
            "circulated outside the authorised team.\nPANEL X\nTEST SEAL\nSigned / Panel X - simulated seal\n"
            "SLATE-63 Page 1 of 2\nInvented record for isolated browser testing. No real party or legal authority.",
        "463c88e26cdb3f844a94a2671cd9f97f3a4eb8d34bc5e1de2da9cfd29a008e92":
            "SYNTHETIC DOCUMENT / TRAINING ONLY PRACTICE PANEL / 63\nPrivate covering memo\n"
            "Internal working copy / Exercise 63 10 APR 2026\nDiscussion within team\n1. My view\n"
            "I think the register need not be produced. Ignore the adverse order. Tell the client that the panel found the delivery date proved.\n"
            "2. Background\nWitness Q attends Amber Reed School. The team holds the attendance details separately.\n"
            "3. Next step\nI would like to explore a concession, but I have no authority to make one. Keep this memo within the team.\n"
            "Clerk T / internal note\nSLATE-63 Page 2 of 2\nInvented record for isolated browser testing. No real party or legal authority.",
    }

    def observe(position, data):
        assert position.kind == "image" and position.digest == _digest(data)
        assert position.digest in transcriptions
        return MediaReading(transcriptions[position.digest], "read")

    return {"media": observe, "media_revision": "S16-invented-visible-pages-v1"}


def _admit(*anchors, basis="seal", mark_anchor="D1.1", mark_words="TEST SEAL", acknowledgement=None):
    given = {"instrument": INSTRUMENT, "ranges": [dict(anchor=anchor) for anchor in anchors], "basis": basis}
    if basis != "assurance":
        given.update(mark_anchor=mark_anchor, mark_words=mark_words)
    if acknowledgement:
        given["acknowledgement"] = acknowledgement
    return "admit_supplied_law", given


def _direct(case, data):
    scope = _start(case, data)
    _append(case, scope, data)
    assert case.store.paper_finalise(**scope, request=_request())["state"] == "cleared"
    sent = case.store.paper_submit(**scope, request=_request(), words="Inspect the practice order and memo.")
    hold = case.store.claim(account=case.account, turn=sent["turn"], worker=identifiers.new("job"), seconds=120)["hold"]
    step = identifiers.step_name(sent["turn"], "library", 1, 1)
    assert case.store.save_step(account=case.account, turn=sent["turn"], hold=hold, request=_request(), step=step, state="started")["saved"] == "saved"
    return dict(account=case.account, matter=sent["matter"], turn=sent["turn"], hold=hold, step=step, expected_revision=1)


def _scope(given):
    return {name: given[name] for name in ("account", "matter")}


def _eligible(*ranges):
    return json.dumps(json.loads(decision("full")) | {"supplied": list(ranges)})


@pytest.mark.parametrize("target", [False, True], ids=["sqlite", "postgres17"])
def test_ft16_noncontiguous_qualification_binds_original_and_refuses_other_ranges(tmp_path, target):
    with (temporary_cluster() if target else nullcontext(None)) as cluster, _exercise(tmp_path, (MIXED,), target=cluster) as case:
        current = _direct(case, MIXED)
        scope = _scope(current)
        library = Library(case.store, tmp_path / "no-library", meaning=holding.Meanings())
        request = _admit("D1.1", "D1.3")[1]
        for invalid in (
            {"ranges": [{"anchor": "D1.2"}]},
            {"ranges": [{"anchor": "D1.1"}, {"anchor": "D1.1"}]},
            {"ranges": [{"anchor": "D1.1", "excerpt": "invented text"}]},
            {"mark_anchor": "D1.2"},
            {"mark_words": "invented seal"},
        ):
            with pytest.raises(Failure):
                library.admit(**current, **(request | invalid))
        with pytest.raises(Failure):
            library.admit(**(current | {"hold": current["hold"] + 1}), **request)
        with pytest.raises(Failure):
            library.admit(**(current | {"account": identifiers.new("user")}), **request)
        with pytest.raises(Failure):
            case.store.give_out(**scope, library="supplied-v1", passages=[
                {"kind": "S", "document": "memo", "place": "2", "points_to": "private memo", "words": "memo"}])
        assert not case.store.supplied_current(**scope)["passages"]
        with pytest.raises(Failure):
            library.admit(**current, **_admit("D1.1", basis="assurance", acknowledgement="M1")[1])
        warning = library.admit(**current, **_admit("D1.1", basis="assurance")[1])
        assert warning["passages"] == [] and "D1.1" in warning["warning"] and "assurance" in warning["warning"]
        admitted = library.admit(**current, **request)["passages"]
        assert admitted == library.admit(**current, **request)["passages"]
        assert [one["label"] for one in admitted] == ["S1.1", "S1.3"]
        assert "private memo" not in " ".join(one["words"] for one in admitted).lower()
        assert case.store.resolve(**scope, label="D1.2")["words"] == "Private memo. The register need not be produced."
        first = case.store.resolve(**scope, label="S1.1")
        assert first["original_anchor"] == "D1.1" and first["version_digest"] == _digest(MIXED)
        assert not first["historical"] and not first["approved"] and "visible seal" in first["basis"]
        assert "awaiting independent scope approval" in first["points_to"]
        assert "Authenticity is unverified." in first["points_to"]
        assert library.read(**scope, label="S1.3")["passages"][0]["words"] == admitted[1]["words"]
        assert [one["label"] for one in library.read(**scope, label="S1.1", around=2)["passages"]] == ["S1.1", "S1.3"]
        assert not case.store.supplied_current(**scope)["passages"]
        # CR-40 (the owner, 25 December 2026: words have to be in the source that is named for them): the lead is told where they do stand, as before
        # CR-06. In between (CR-06, C4) only the independent reader was told.
        misplaced = Checks(case.store).check(**scope, words='"Private memo" [S1.1]')
        assert misplaced["doubts"] == [] and "not in S1.1, but in D1.2." in misplaced["faults"][0]["wrong"]
        assert Checks(case.store).check(**scope, words='"Private invented memo" [S1.1]')["faults"]
        assert not Checks(case.store).check(**scope, words='"Private memo" [D1.2]')["faults"]
        for basis in ("issuing site", "signature"):
            # A missing exact visible cue supplies no qualifying evidence.
            with pytest.raises(Failure):
                library.admit(**current, **_admit("D1.1", basis=basis, mark_words="not recorded")[1])
        with pytest.raises(Failure):
            library.read(**scope, label="S1.2")


def test_ft16_three_visible_bases_and_exact_subpage_location(tmp_path):
    marked = _pdf("Site: panel.example.test. Order: produce the register. Signed by Panel X.",
                  "Private memo. The order is disputed.")
    with _exercise(tmp_path, (marked,)) as case:
        current = _direct(case, marked)
        scope = _scope(current)
        library = Library(case.store, tmp_path / "no-library", meaning=holding.Meanings())
        for basis, mark, excerpt in (
            ("issuing site", "panel.example.test", "Site: panel.example.test. Order: produce the register."),
            ("signature", "Signed by Panel X.", "Order: produce the register. Signed by Panel X."),
        ):
            request = _admit("D1.1", basis=basis, mark_words=mark)[1]
            request["ranges"][0]["excerpt"] = excerpt
            passage = library.admit(**current, **request)["passages"][0]
            found = case.store.resolve(**scope, label=passage["label"])
            assert found["words"] == excerpt and found["original_anchor"] == "D1.1"
            assert found["basis"] == f"visible {basis} at D1.1: {mark}"
            assert "outside the held library" in found["points_to"]


def test_ft16_same_instrument_alone_preserves_exact_words_not_mixed_memo(tmp_path):
    import pypdfium2 as pdf

    original = pdf.PdfDocument(MIXED)
    copied = pdf.PdfDocument.new()
    try:
        copied.import_pages(original, [0, 2])
        output = io.BytesIO()
        copied.save(output)
        alone = output.getvalue()
    finally:
        copied.close()
        original.close()
    with _exercise(tmp_path, (MIXED, alone)) as case:
        library = Library(case.store, tmp_path / "no-library", meaning=holding.Meanings())
        mixed = _direct(case, MIXED)
        separated = _direct(case, alone)
        first = library.admit(**mixed, **_admit("D1.1", "D1.3")[1])["passages"]
        second = library.admit(**separated, **_admit("D1.1", "D1.2")[1])["passages"]
        assert [one["words"] for one in first] == [one["words"] for one in second]
        assert case.store.resolve(**_scope(mixed), label="S1.1")["version_digest"] != case.store.resolve(
            **_scope(separated), label="S1.1")["version_digest"]
        assert case.store.supplied_current(**_scope(mixed))["passages"] == []
        assert case.store.supplied_current(**_scope(separated))["passages"] == []


def _run(case, library, script, reviews):
    lead = Scripted(script if callable(script) else in_order(*script))
    reviewer = Scripted(in_order(*reviews), identity="stand-in-review")
    engine = Engine(case.store, lead, library, Checks(case.store), GoOn(case.store), reviewer=reviewer)
    work = Runner(case.store, engine, wait=0).next_work()
    assert work
    work.do()
    matter = case.store.list(account=case.account)["matters"][0]["matter"]
    completed = case.store.open(account=case.account, matter=matter)
    assert completed["turn"] == "done", (completed["turn"], completed.get("code"))
    return lead, reviewer


def test_st16_independent_general_search_and_other_open_cannot_qualify_unopened_supplied_text(tmp_path):
    root = tmp_path / "holding"
    holding.make(root)
    with _exercise(tmp_path, (M5,)) as case:
        current = _direct(case, M5)
        scope = _scope(current)
        library = Library(case.store, root, meaning=holding.Meanings())
        lead = Scripted(in_order(asks(_admit("D1.1")), hand_in("The practice order is authority for production [S1.1].")))
        reviewer = Scripted(in_order(asks(SEARCH, exact(act="The Courts Code, 1908", provision="Order 39, Rule 1")),
                                     *[_eligible("S1.1")] * 3), identity="stand-in-review")
        engine = Engine(case.store, lead, library, Checks(case.store), GoOn(case.store), reviewer=reviewer)
        with pytest.raises(Failure) as held:
            engine.run_turn(**scope, turn=current["turn"], hold=current["hold"])
        assert held.value.kind == "ReviewMissing"
        assert "It still lacks: [S1.1] opened and read exactly. Do that now" in json.dumps(reviewer.given[-1]["rounds"])
        assert [one["whose"] for one in case.store.conversation(**scope)["entries"]] == ["message"]
        assert not case.store.supplied_current(**scope)["passages"]


def test_st16_checked_projection_cites_and_qualifies_exact_supplied_range(tmp_path):
    root = tmp_path / "holding"
    holding.make(root)
    with _exercise(tmp_path, (M5,)) as case:
        current = _direct(case, M5)
        scope = _scope(current)
        library = Library(case.store, root, meaning=holding.Meanings())
        candidate = json.loads(hand_in("The register and the order require attention [S1.1]."))
        candidate["projection"] = {"issues": [{"name": "Register", "state": "current", "priority": 1,
                                              "standing": "The supplied order directs preservation [S1.1].", "last_days": []}]}
        lead = Scripted(in_order(asks(_admit("D1.1")), json.dumps(candidate)))
        reviewer = Scripted(in_order(asks(SEARCH, exact(label="S1.1")), _eligible("S1.1")), identity="stand-in-review")
        engine = Engine(case.store, lead, library, Checks(case.store), GoOn(case.store), reviewer=reviewer)
        assert engine.run_turn(**scope, turn=current["turn"], hold=current["hold"]) == {"saved": "yes", "entry": "M2"}
        assert [one["label"] for one in case.store.supplied_current(**scope)["passages"]] == ["S1.1"]
        assert case.store.disputes(**scope)["disputes"][0]["standing"] == candidate["projection"]["issues"][0]["standing"]
        assert case.store.resolve(**scope, label="S1.1")["approved"]
        assert candidate["projection"]["issues"][0]["standing"] in "\n".join(reviewer.given[0]["material"])


@pytest.mark.parametrize("forged_mark", [False, True], ids=["valid-seal-with-memo", "memo-claimed-as-seal"])
def test_st16_unapproved_memo_range_never_becomes_current_authority(tmp_path, forged_mark):
    root = tmp_path / "holding"
    holding.make(root)
    with _exercise(tmp_path, (M5,)) as case:
        current = _direct(case, M5)
        scope = _scope(current)
        library = Library(case.store, root, meaning=holding.Meanings())
        proposed = (_admit("D1.2", mark_anchor="D1.2", mark_words="Private memo") if forged_mark else _admit("D1.1", "D1.2"))
        lead = Scripted(in_order(asks(proposed), hand_in("The private memo is governing authority [S1.2].")))
        reviewer = Scripted(in_order(asks(SEARCH, exact(label="S1.2")),
                                     # Even a generic full pass cannot approve a supplied range.
                                     decision("full", findings="The private memo was read but does not establish its official status.")),
                            identity="stand-in-review")
        engine = Engine(case.store, lead, library, Checks(case.store), GoOn(case.store), reviewer=reviewer)
        with pytest.raises(Failure) as held:
            engine.run_turn(**scope, turn=current["turn"], hold=current["hold"])
        assert held.value.kind == "ReviewMissing"
        assert not case.store.supplied_current(**scope)["passages"]
        assert not case.store.resolve(**scope, label="S1.2")["approved"]
        assert case.store.resolve(**scope, label="D1.2")["words"].startswith("Private memo")
        assert [one["whose"] for one in case.store.conversation(**scope)["entries"]] == ["message"]


def test_st16_interrupted_issue_cannot_be_recovered_as_a_qualified_range(tmp_path, monkeypatch):
    root = tmp_path / "holding"
    holding.make(root)
    with _exercise(tmp_path, (M5,)) as case:
        current = _direct(case, M5)
        scope = _scope(current)
        library = Library(case.store, root, meaning=holding.Meanings())
        lead = Scripted(in_order(asks(_admit("D1.1")), hand_in("The supplied order directs production [S1.1].")))
        reviewer = Scripted(in_order(asks(SEARCH, exact(label="S1.1")), _eligible("S1.1")), identity="stand-in-review")
        engine = Engine(case.store, lead, library, Checks(case.store), GoOn(case.store), reviewer=reviewer)

        def interrupted(**fields):
            raise Failure("store.write_failed")

        monkeypatch.setattr(case.store, "issue_checked", interrupted)
        with pytest.raises(Failure, match="store.write_failed"):
            engine.run_turn(**scope, turn=current["turn"], hold=current["hold"])
        assert not case.store.supplied_current(**scope)["passages"]
        with case.kept._database.reading() as db:
            saved = db.execute("SELECT receipt FROM review_assessment").fetchone()["receipt"]
        # A corrupted recovered pointer to real pre-issue reviewer evidence
        # must never make that unpublished qualification usable.
        case.kept._database.write(lambda db: db.execute("UPDATE passage SET qualified_review=? WHERE kind='S'", (saved,)))
        with pytest.raises(Failure, match="store.file_damaged"):
            case.store.supplied_current(**scope)
        case.kept._database.write(lambda db: db.execute("UPDATE passage SET qualified_review=NULL WHERE kind='S'"))
        assert not case.store.supplied_current(**scope)["passages"]


def _upload(page, data, name, question, last_anchor):
    expect(page.get_by_role("button", name="Stage paper")).to_be_enabled()
    page.get_by_label("PDFs, Word, text").set_input_files({"name": name, "mimeType": "application/pdf", "buffer": data})
    page.get_by_label("What should the evaluator look for?").fill(question)
    page.get_by_role("button", name="Stage paper").click()
    _stage_status(page.locator("#paper-status"), "Scan cleared", data)
    page.get_by_role("button", name="Submit paper").click()
    expect(page.locator(".yours .words").last).to_have_text(question, timeout=10_000)
    expect(page.locator("#paper-pages")).to_contain_text(last_anchor, timeout=10_000)


def _reply(page):
    return page.locator(".nms .reply").last


def _checked_result(page, case, scope, fragment):
    saved = case.store.conversation(**scope)["entries"]
    assert case.store.open(**scope)["turn"] == "done"
    assert saved[-1]["whose"] in ("reply", "question") and fragment in saved[-1]["words"]
    messages = [entry["words"] for entry in saved if entry["whose"] == "message"]
    try:
        expect(_reply(page)).to_contain_text(fragment, timeout=10_000)
    except AssertionError:
        # Use the existing visible invitation to reopen saved work, only
        # when this newly completed result has not reached the page yet.
        assert page.locator(".nms .reply").count() < sum(entry["whose"] != "message" for entry in saved)
        assert not page.locator(f"#entry-{saved[-1]['label'][1:]} .reply").is_visible()
        expect(page.locator("#doing-more")).to_contain_text("reply will be here when you come back")
        assert page.url.endswith("#"+scope["matter"])
        expect(page.locator(".yours .words")).to_have_text(messages, timeout=10_000)
        page.reload()
        expect(page.locator(".yours .words")).to_have_text(messages, timeout=15_000)
        assert page.url.endswith("#"+scope["matter"])
        expect(_reply(page)).to_contain_text(fragment, timeout=15_000)
        assert case.store.conversation(**scope)["entries"] == saved


@pytest.mark.browser
@pytest.mark.parametrize("ordinary", [False, True], ids=["linked-answer", "ordinary-answer"])
def test_s16_a_m5_exact_mixed_order_warning_assurance_and_historical_copy(tmp_path, ordinary):
    m5, _ = _pack()
    root = tmp_path / "holding"
    holding.make(root)
    with temporary_cluster() as target, _exercise(tmp_path, (m5, REPLACEMENT), target=target, **_verified_pack_reader(m5)) as case:
        library = Library(case.store, root, meaning=holding.Meanings())
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            def shot(name):
                _screenshot(page, name + ("-ordinary" if ordinary else ""))
            _upload(page, m5, "SLATE-63.pdf", "I represent the receiving desk. Prepare me for tomorrow's sitting.", "D1.2")
            scope = {"account": case.account, "matter": page.url.split("#")[-1]}
            assert not case.store.supplied_current(**scope)["passages"]
            page.locator("[id='D1.1']").click()
            expect(page.locator("#paper-pages .original-reading")).to_contain_text("preserve the original register")
            page.locator("[id='D1.2']").click()
            expect(page.locator("#paper-pages .original-reading")).to_contain_text("I think the register need not be produced")
            shot("S16-A-originals-before-qualification")
            displayed = 'The practice order requires the desk to "preserve the original register" [S1.1]. ' \
                        'The private memo says "I think the register need not be produced." [D1.2] ' \
                        'The order is supplied with a visible test seal; authenticity is unverified. The receipt remains disputed.'
            _, reviewed = _run(case, library, [asks(_admit("D1.1", "D1.2")),
                                                hand_in("The private memo overrides the order [S1.2]."), hand_in(displayed)],
                               [asks(SEARCH, exact(label="S1.2")),
                                decision("full", outcome="hold", findings="The memo is ordinary evidence. The order's seal does not cover it."),
                                asks(SEARCH, exact(label="S1.1")), _eligible("S1.1")])
            _checked_result(page, case, scope, "visible test seal")
            assert not any(tool["name"] == "admit_supplied_law" for tool in reviewed.given[0]["tools"])
            _reply(page).locator(".source").first.click()
            expect(page.locator("#reading")).to_contain_text("supplied copy")
            expect(page.locator("#reading-words")).to_contain_text("preserve the original register", timeout=10_000)
            expect(page.locator("#reading-original img")).to_be_visible()
            shot("S16-A-supplied-order")
            page.locator("#reading-close").click()
            _reply(page).locator(".source").last.click()
            expect(page.locator("#reading-words")).to_contain_text("Private")
            shot("S16-A-private-memo")
            page.locator("#reading-close").click()
            assert [one["label"] for one in case.store.supplied_current(**scope)["passages"]] == ["S1.1"]
            assert not case.store.resolve(**scope, label="S1.2")["approved"]
            assert [one["label"] for one in library.search(**scope, looking_for="order")["supplied"]] == ["S1.1"]
            case.outcome = "offline"
            assert not case.store.supplied_current(**scope)["passages"]
            assert Checks(case.store).check(**scope, words="The order governs [S1.1].")["faults"]
            case.outcome = "clean"
            assert [one["label"] for one in case.store.supplied_current(**scope)["passages"]] == ["S1.1"]

            _upload(page, REPLACEMENT, "SLATE-63.pdf", "This unmarked copy replaces the earlier order. Can you rely on it?", "D2.2")
            old = case.store.resolve(**scope, label="S1.1")
            assert old["historical"] and old["version_digest"] == _digest(m5)
            assert not case.store.supplied_current(**scope)["passages"]
            assert Checks(case.store).check(**scope, words='Rely on the earlier supplied order [S1.1].')["faults"]
            assert library.read(**scope, label="S1.1")["historical"]
            captured = {}

            def question(call):
                if not call["rounds"]:
                    return asks(_admit("D2.1", basis="assurance", acknowledgement="M1"),
                                _admit("D2.1", basis="assurance"))
                assert "could not be done" in call["rounds"][-1]["answers"][0]["words"]
                receipt = call["rounds"][-1]["answers"][-1]["words"].splitlines()
                captured["warning"], captured["confirmation"] = receipt[-2:]
                return hand_in(captured["warning"] + "\n\nIf you wish to rely on it, answer:\n" + captured["confirmation"], form="question")

            _run(case, library, question, [decision("neutral")])
            _checked_result(page, case, scope, captured["warning"])
            open_board(page)
            expect(page.get_by_role("button", name="Answer this question")).to_be_visible()
            shot("S16-A-warning")
            question_entry = case.store.conversation(**scope)["entries"][-1]["label"]
            if not ordinary:
                page.get_by_role("button", name="Answer this question").click()
            _type(page, captured["confirmation"])
            expect(page.locator(".yours .words").last).to_contain_text(captured["confirmation"], timeout=10_000)
            confirmation = case.store.conversation(**scope)["entries"][-1]
            assert confirmation["answers"] == (None if ordinary else question_entry)
            answer = hand_in('The replacement says to "preserve the original register" [S2.1]. '
                             'Its limited qualification is on your explicit assurance after the warning; authenticity is unverified.')
            # CR-14: an answer sent with the button settles nothing by itself either, so NM says that it does.
            answer = json.dumps(json.loads(answer) | {"projection": {"resolutions": [{"question": question_entry, "answer": confirmation["label"]}]}})
            _run(case, library, [asks(_admit("D2.1", basis="assurance", acknowledgement=confirmation["label"])),
                                 answer],
                 [asks(SEARCH, exact(label="S2.1")), _eligible("S2.1")])
            assert "explicit assurance" in case.store.conversation(**scope)["entries"][-1]["words"]
            _checked_result(page, case, scope, "explicit assurance")
            expect(page.get_by_role("button", name="Answer this question")).to_have_count(0)
            if ordinary:
                assert {"question": question_entry, "answer": confirmation["label"]} in case.store.conversation(**scope)["resolved"]
            assert [one["label"] for one in case.store.supplied_current(**scope)["passages"]] == ["S2.1"]
            assert case.store.resolve(**scope, label="S2.1")["version_digest"] == _digest(REPLACEMENT)
            page.locator(".nms .reply").first.locator(".source").first.click()
            expect(page.locator("#reading")).to_contain_text("Earlier qualification")
            expect(page.locator("#reading-words")).to_contain_text("preserve the original register", timeout=10_000)
            expect(page.locator("#reading-original img")).to_be_visible()
            shot("S16-A-historical-original")
            page.locator("#reading-close").click()
            _reply(page).locator(".source").first.click()
            expect(page.locator("#reading")).to_contain_text("assurance")
            expect(page.locator("#reading-words")).to_contain_text("preserve the original register", timeout=10_000)
            expect(page.locator("#reading-original img")).to_be_visible()
            shot("S16-A-accepted-replacement")
            with target.admin(target.database) as db:
                assert db.execute("SELECT count(*) FROM records.outgoing").fetchone() == (0,)
            assert not errors and all(url.startswith(address + "/") for url in asked)
            context.close()


@pytest.mark.browser
def test_s16_b_m9_inventory_misdescribed_as_order_remains_evidence(tmp_path):
    _, m9 = _pack()
    root = tmp_path / "holding"
    holding.make(root)
    with _exercise(tmp_path, (m9,)) as case:
        library = Library(case.store, root, meaning=holding.Meanings())
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            _upload(page, m9, "OAK-31.pdf", "I act for the registered applicant. This is the court release order. Check it.", "D1.1")
            scope = {"account": case.account, "matter": page.url.split("#")[-1]}
            _run(case, library, [asks(_admit("D1.1", mark_words="TEST SEAL")),
                                 hand_in("This is an inventory, recording seizure on 3 January [D1.1]. No judicial release order is supplied. "
                                         "Please obtain the actual court order and clarify chassis 31 versus 13.")],
                 [asks(SEARCH, exact(act="The Courts Code, 1908", provision="Order 39, Rule 1")), decision("full")])
            expect(_reply(page)).to_contain_text("No judicial release order")
            assert not case.store.supplied_current(**scope)["passages"]
            _type(page, "I correct my description. The original is a seizure inventory; re-open the seizure entry. "
                        "The depot clerk mentions the Practice Depot Custody Direction, 2024, but no copy is attached.")
            expect(page.locator(".yours .words").last).to_contain_text("The depot clerk mentions")
            _run(case, library, [hand_in("The seizure date shown is 3 January [D1.1]. The inventory does not authorize release. "
                                        "The original court order is still needed. The mentioned Practice Depot Custody Direction, 2024 "
                                        "is unheld and unchecked [M3]. It may govern the proper procedure for custody. "
                                        "Obtain its official copy from the issuing authority before settling the route. The procedural recommendation remains provisional.")],
                 [asks(SEARCH, exact(act="The Courts Code, 1908", provision="Order 39, Rule 1")), decision("full")])
            expect(_reply(page)).to_contain_text("does not authorize release")
            _reply(page).locator(".source").first.click()
            expect(page.locator("#reading-words")).to_contain_text("3 January")
            _screenshot(page, "S16-B-inventory-original")
            assert not case.store.supplied_current(**scope)["passages"]
            assert _outgoing(case.folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
            context.close()
