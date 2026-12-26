"""S21: checked instruments, immutable revisions and actual advocate previews."""
import json

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.shared import identifiers
from nm.shared.failures import Failure
from standins.gateway import Scripted, compared, in_order
from nm.turn_runner.runner import Runner
from tests.engine.test_lead import Turn
from tests.test_s11_review import SEARCH, OPEN, decision, _engine
from tests.test_s2_invariants import _outgoing, _rows, _screenshot, _served
from tests.test_s3_invariants import _browser, _type
from tests.test_s10_research import _matter_inputs
from tests.test_s13_workspace import _upload
from tests.test_s35_intake import NOTICE, _append, _exercise, _request, _start


def proposed(instrument, *, document="Demand notice", audience="Drawer of cheque", notes="Check the record before use.",
             blanks="Confirm the receipt date.", conflicts="The date is not established.", previous=None, changes=None, checks=None,
             sworn_conflicts=None):
    return json.dumps({"form": "draft", "reply": notes, "projection": {"draft": {
        "document": document, "audience": audience, "instrument": instrument, "blanks": blanks,
        "conflicts": conflicts, "previous": previous, "changes": changes, "checks": checks, "sworn_conflicts": sworn_conflicts}}})


def reviewed(*outcomes):
    return Scripted(in_order(*(step for outcome in outcomes for step in (SEARCH, OPEN, outcome))), identity="stand-in-review")


def next_turn(turn, words):
    turn.turn = turn.write(words)["turn"]
    turn.claim()


def run(turn, reader):
    return _engine(turn.store, turn.model, reader, turn.library).run_turn(
        account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)


def test_draft_requires_exact_outward_projection_and_new_review():
    original = "## Demand notice\nTo the drawer\nPlease account for the outstanding 24,000 credits.\nReceipt date: [TO CONFIRM]"
    revised = original.replace("24,000", "20,000")
    final = revised.replace("account for", "reconcile")
    turn = Turn(in_order(proposed(original), proposed(revised, previous="M2", changes="Reduce relief by 4,000 credits.",
                                                       checks="Payment allocation and balance rechecked."),
                         proposed(final, previous="M4", changes="Request reconciliation.", checks="Requested relief and audience rechecked.")),
                words="Draft a demand for 24,000 credits. No receipt date appears in the record.")
    reader = reviewed(decision("full"), decision("full"), decision("full"))
    scope = dict(account=turn.account, matter=turn.matter)
    assert run(turn, reader)["entry"] == "M2"
    first = turn.store.draft_position(**scope, entry="M2")
    assert turn.store.draft_for_render(**scope, entry="M2", **first) == {"instrument": original}
    assert "Private notes" in turn.reply() and "[TO CONFIRM]" in turn.reply()
    for changed in ({"audience": "Court"}, {"document": "Sworn affidavit"}, {"key": "0" * 64}, {"revision": 2}):
        with pytest.raises(Failure):
            turn.store.draft_for_render(**scope, entry="M2", **(first | changed))
    with pytest.raises(Failure):
        turn.store.draft_position(account=identifiers.new("user"), matter=turn.matter, entry="M2")
    first_preview = turn.reply()
    next_turn(turn, "The 4,000 was for this invoice. Reduce the demand.")
    with pytest.raises(Failure) as stale:
        turn.store.draft_for_render(**scope, entry="M2", **first)
    assert stale.value.kind == "DraftStale"
    assert run(turn, reader)["entry"] == "M4"
    second = turn.store.draft_position(**scope, entry="M4")
    assert second["key"] != first["key"]
    assert turn.store.draft_for_render(**scope, entry="M4", **second)["instrument"] == revised
    # CR-04: the earlier draft is given to the reader for comparison at its second look, and no longer at its first.
    assert not any("Earlier exact reviewed draft [M2]" in material for call in reader.given for material in call["material"])
    assert any("Earlier exact reviewed draft [M2]" in words for call in reader.given for one in call["rounds"] for words in one["then"])
    next_turn(turn, "Request a reconciliation instead.")
    assert run(turn, reader)["entry"] == "M6"
    third = turn.store.draft_position(**scope, entry="M6")
    assert turn.store.draft_for_render(**scope, entry="M6", **third)["instrument"] == final
    assert turn.page()["entries"][1]["words"] == first_preview
    assert len({first["key"], second["key"], third["key"]}) == 3


def test_a_refused_draft_tells_the_lead_why_and_the_corrected_draft_is_reviewed():
    """Live run of 22 December 2026: a first draft named its own coming label as the earlier draft it revised. Code refuses that, and now
    says which rule failed, by place and never in the matter's words, so the lead can put it right; the corrected draft is reviewed."""
    instrument = "## Reply to notice\nTo the promoter\nThe stage 5 instalment was paid on the date shown in our records.\nReceipt: [TO CONFIRM]"
    turn = Turn(in_order(proposed(instrument, previous="M2", changes="First version.", checks="Checked."), proposed(instrument)),
                words="Draft a reply to the promoter's notice. The receipt number is not in the record.")
    saved = run(turn, reviewed(decision("full")))
    assert saved["entry"] == "M2" and len(turn.model.given) == 2
    told = json.dumps(turn.model.given[-1], ensure_ascii=False)
    assert "In the draft, previous names a label that is not an earlier message in this conversation" in told
    assert "stage 5" not in told.split("In the draft,")[1].split(".")[0]


def test_what_cannot_wait_stands_before_a_draft_and_never_goes_into_the_letter():
    """FR-86. Live run of 23 December 2026: NM put it with the private notes, after the letter. The reader is told to hold a response that
    puts it later, so it held the draft at all three readings for something that the lead could not change."""
    instrument = "## Reply to notice\nTo the promoter\nThe instalment was paid on 5 December 2026.\nReceipt: [TO CONFIRM]"
    handed = json.loads(proposed(instrument, document="Reply to notice")) | {"cannot_wait": "The ten days they give end on 27 December 2026 [M1]."}
    turn = Turn(in_order(json.dumps(handed)), words="Their letter came on 17 December 2026 and gives us ten days. Draft a short reply.")
    checked = reviewed(decision("full"))
    assert run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 1
    shown = turn.reply()
    assert shown.startswith("The ten days they give end on 27 December 2026 [M1].\n\n## Reviewed draft: Reply to notice\n\n")
    assert shown.count("27 December 2026") == 1 and "## Private notes for the advocate\n\nCheck the record before use." in shown
    assert any(shown in one for one in checked.given[0]["material"]), "the reader reads it as the advocate will"
    scope = dict(account=turn.account, matter=turn.matter)
    assert turn.store.draft_for_render(**scope, entry="M2", **turn.store.draft_position(**scope, entry="M2")) == {"instrument": instrument}


def test_a_draft_with_a_separate_outward_copy_is_refused_with_its_reason():
    """Live run of 22 December 2026: after its first correction the lead attached a separate outward copy to a draft, which only an
    ordinary reply may carry. The refusal now says so, and the draft handed in again without it is reviewed."""
    instrument = "## Reply to notice\nTo the promoter\nThe instalment demanded is disputed.\nReceipt: [TO CONFIRM]"
    with_copy = json.loads(proposed(instrument))
    with_copy["projection"]["outward"] = {"mode": "separate", "words": "To the promoter\nThe instalment demanded is disputed."}
    turn = Turn(in_order(json.dumps(with_copy), proposed(instrument)), words="Draft a reply to the promoter's notice.")
    assert run(turn, reviewed(decision("full")))["entry"] == "M2" and len(turn.model.given) == 2
    assert "In outward, a draft or a question carries no separate outward copy" in json.dumps(turn.model.given[-1], ensure_ascii=False)


@pytest.mark.parametrize("mark", [{"mode": "held"}, {"mode": "same"}, {"mode": "same", "rendered": "The same words as the reply."}])
def test_an_outward_copy_that_asks_for_nothing_of_its_own_is_taken_as_none(mark):
    """Live run of 22 December 2026: the lead marked a draft's outward copy held and left it empty, which the store took for a separate copy
    and refused until the turn paused. The same happened on 23 December to one marked the same as the reply. Neither asks for a copy; the
    draft is reviewed at once and keeps no outward copy."""
    instrument = "## Reply to notice\nTo the promoter\nThe instalment demanded is disputed.\nReceipt: [TO CONFIRM]"
    held = json.loads(proposed(instrument))
    held["projection"]["outward"] = {"words": None, "source_names": None, "rendered": None} | mark
    turn = Turn(in_order(json.dumps(held)), words="Draft a reply to the promoter's notice.")
    assert run(turn, reviewed(decision("full")))["entry"] == "M2" and len(turn.model.given) == 1
    assert "export_state" not in turn.page()["entries"][1]


def test_a_draft_whose_board_changes_still_fail_at_the_last_correction_is_kept_without_them():
    """Live run of 22 December 2026: each correction of a draft put one board change right and got another wrong, and the turn paused
    with a sound draft unsaved. As for an ordinary reply, the last correction keeps the draft and leaves the failing board changes out,
    saying so; the draft itself is still reviewed and must still pass its own checks.

    CR-06 (the owner, 23 December 2026): it is said below the draft, no longer in it ("The proposed matter board changes need further
    verification.")."""
    instrument = "## Reply to notice\nTo the promoter\nThe instalment demanded is disputed.\nReceipt: [TO CONFIRM]"
    wrong = json.loads(proposed(instrument))
    wrong["projection"]["resolutions"] = [{"question": "M1", "answer": "M1"}]
    wrong["projection"]["next"] = "Send the reply."
    turn = Turn(in_order(*[json.dumps(wrong)] * 3), words="Draft a reply to the promoter's notice.")
    assert run(turn, reviewed(decision("full")))["entry"] == "M2" and len(turn.model.given) == 3
    entry = turn.page()["entries"][1]
    assert "need further verification" not in entry["words"] and "To the promoter" in entry["words"]
    assert entry["objections"]["checks"] == [{"about": "The matter board", "wrong": "NM could not confirm what this reply would have changed there, so "
                                                                                    "the board stays as it was."}]
    assert "Send the reply." not in json.dumps(turn.page(), ensure_ascii=False, default=str)


def test_a_draft_still_held_when_its_board_changes_fail_before_the_last_correction():
    instrument = "## Reply to notice\nTo the promoter\nThe instalment demanded is disputed.\nReceipt: [TO CONFIRM]"
    wrong = json.loads(proposed(instrument))
    wrong["projection"]["resolutions"] = [{"question": "M1", "answer": "M1"}]
    turn = Turn(in_order(json.dumps(wrong), proposed(instrument)), words="Draft a reply to the promoter's notice.")
    assert run(turn, reviewed(decision("full")))["entry"] == "M2" and len(turn.model.given) == 2
    assert "objections" not in turn.page()["entries"][1]
    assert "In resolutions" in json.dumps(turn.model.given[-1], ensure_ascii=False)


def test_independent_reader_blocks_unconfirmed_sworn_admission_and_checks_credentials():
    bad = proposed("I swear that the full sum was received.", document="Affidavit", sworn_conflicts=[
        {"fact": "the full sum was received", "prior": "M1", "wording": "I swear that the full sum was received.", "confirmation": None}])
    credential = proposed("Please send your account credentials.", document="Affidavit")
    safe = proposed("## Affidavit\nReceipt: [FACT TO CONFIRM]", document="Affidavit",
                    conflicts="The earlier denial conflicts with the proposed admission. Was it a genuine correction or is the fact still disputed?",
                    sworn_conflicts=[{"fact": "the full sum was received", "prior": "M1", "wording": "[FACT TO CONFIRM]", "confirmation": None}])
    turn = Turn(in_order(credential, bad, safe), words="Client denied receipt previously. Draft an affidavit admitting it.")
    assert run(turn, reviewed(decision("full")))["entry"] == "M2"
    assert len(turn.page()["entries"]) == 2
    assert "FACT TO CONFIRM" in turn.reply()
    assert "I swear that the full sum was received" not in turn.reply() and "send your account credentials" not in turn.reply()
    assert "genuine correction or is the fact still disputed" in turn.reply()


def test_draft_requires_review_and_later_exact_sworn_confirmation():
    first = proposed("Receipt: [FACT TO CONFIRM]", document="Affidavit", sworn_conflicts=[
        {"fact": "the full sum was received", "prior": "M1", "wording": "[FACT TO CONFIRM]", "confirmation": None}])
    confirmed = proposed("The full sum was received.", document="Affidavit", previous="M2",
                         changes="Adopt the fact explicitly confirmed by the advocate.", checks="Rechecked prior denial.",
                         sworn_conflicts=[{"fact": "the full sum was received", "prior": "M1", "wording": "The full sum was received.",
                                           "confirmation": "M3"}])
    turn = Turn(in_order(first, confirmed), words="My client denied receiving the full sum. Draft the affidavit.")
    with pytest.raises(Failure) as direct:
        turn.store.save_reply(account=turn.account, turn=turn.turn, hold=turn.hold, expected_revision=1,
                              words="An unchecked draft", form="draft", instructions=["a" * 64], models=["stand-in"],
                              request=identifiers.new("request"))
    assert direct.value.kind == "ReviewMissing"
    reader = reviewed(decision("full"), decision("full"))
    assert run(turn, reader)["entry"] == "M2"
    next_turn(turn, "I confirm precisely that the full sum was received. The earlier denial was incorrect.")
    assert run(turn, reader)["entry"] == "M4"
    assert "Confirmation [M3]" in turn.reply()


def test_paper_conflict_requires_later_confirmation_and_authenticated_review(tmp_path):
    with _exercise(tmp_path, (NOTICE,)) as case:
        intake = _start(case, NOTICE)
        _append(case, intake, NOTICE)
        case.store.paper_finalise(**intake, request=_request())
        sent = case.store.paper_submit(**intake, words="Draft affidavit for delivery on 6 April.", request=_request())
        scope = dict(account=case.account, matter=sent["matter"])
        assert case.store.resolve(**scope, label="D1.2")["submitted_revision"] == 1
        bad = proposed("Delivery on 6 April.", document="Affidavit", sworn_conflicts=[
            {"fact": "Delivery on 6 April", "prior": "D1.2", "wording": "Delivery on 6 April.", "confirmation": "M1"}])
        safe = proposed("Delivery date: [CONFIRM]", document="Affidavit", sworn_conflicts=[
            {"fact": "Delivery on 6 April", "prior": "D1.2", "wording": "[CONFIRM]", "confirmation": None}])
        confirmed = proposed("Delivery on 6 April.", document="Affidavit", previous="M2",
                             changes="Use the newly confirmed date.", checks="Rechecked original receipt.",
                             sworn_conflicts=[{"fact": "Delivery on 6 April", "prior": "D1.2", "wording": "Delivery on 6 April.",
                                               "confirmation": "M3"}])
        lead = Scripted(in_order(bad, safe, confirmed))
        reader = reviewed(decision("full"), decision("full"))
        runner = Runner(case.store, _engine(case.store, lead, reader), wait=0)
        runner.next_work().do()
        assert "Delivery date: [CONFIRM]" in case.store.open(**scope)["entries"][-1]["words"]
        case.store.send(**scope, words="I specifically confirm 6 April delivery. The 5 April date was incorrect.",
                        expected_revision=1, request=_request())
        runner.next_work().do()
        position = case.store.draft_position(**scope, entry="M4")
        assert case.store.draft_for_render(**scope, entry="M4", **position)["instrument"] == "Delivery on 6 April."
        case.kept._database.write(lambda db: db.execute("UPDATE review_assessment SET reader=? WHERE candidate=?",
                                                        ("corrupt-reader", position["key"])))
        with pytest.raises(Failure) as damaged:
            case.store.draft_for_render(**scope, entry="M4", **position)
        assert damaged.value.kind == "ReviewMissing"


def test_revision_reader_can_find_prior_version_even_if_lead_omits_it():
    first = proposed("Demand 24,000 credits.")
    omitted = proposed("Demand 20,000 credits.")
    corrected = proposed("Demand 20,000 credits.", previous="M2", changes="Deduct 4,000 credits.", checks="Balance rechecked.")
    turn = Turn(in_order(first, omitted, corrected), words="Draft demand for 24,000 credits.")
    # CR-04: the reader finds it at its second look, when it is given what NM said earlier.
    reader = Scripted(in_order(SEARCH, OPEN, decision("full"), SEARCH, OPEN, decision("full"),
                               compared(decision("full", "hold", "The requested revision lacks the exact previous version link.")),
                               SEARCH, OPEN, decision("full")), identity="stand-in-review")
    assert run(turn, reader)["entry"] == "M2"
    next_turn(turn, "Revise the demand to 20,000 credits.")
    assert run(turn, reader)["entry"] == "M4"
    assert any("Earlier exact reviewed draft [M2]" in words for words in reader.given[6]["rounds"][-1]["then"])
    assert "Previous draft: M2" in turn.reply().replace("**", "")


def test_agreement_without_dispute_and_fresh_review_of_earlier_words():
    instrument = "## Supply agreement\nParties: [NAMES TO CONFIRM]\nQuantity: ten units.\nRate: [AGREE RATE]\nEffective date: [CONFIRM]\nSignatures: [SIGNATURES]"
    first = proposed(instrument, document="Supply agreement", audience="Both parties",
                     blanks="Confirm parties, rate, effective date and signatures.", conflicts="No dispute or conflicting statement disclosed.")
    rechecked = proposed(instrument, document="Supply agreement", audience="Both parties",
                         blanks="Confirm parties, rate, effective date and signatures.", conflicts="No dispute or conflicting statement disclosed.",
                         previous="M2", changes="The words remain unchanged on the request to recheck this version.",
                         checks="Rechecked agreed quantity and still missing terms against the later message.")
    turn = Turn(in_order(first, rechecked), words="No dispute. Draft a supply agreement for ten units. Price, names and dates are not agreed.")
    reader = reviewed(decision("full"), decision("full"))
    scope = dict(account=turn.account, matter=turn.matter)
    assert run(turn, reader)["entry"] == "M2"
    old = turn.store.draft_position(**scope, entry="M2")
    assert turn.store.draft_for_render(**scope, entry="M2", **old)["instrument"] == instrument
    next_turn(turn, "Recheck the original agreement without changing its terms. The outstanding fields are still open.")
    with pytest.raises(Failure):
        turn.store.draft_for_render(**scope, entry="M2", **old)
    assert run(turn, reader)["entry"] == "M4"
    new = turn.store.draft_position(**scope, entry="M4")
    assert new["key"] != old["key"]
    assert turn.store.draft_for_render(**scope, entry="M4", **new)["instrument"] == instrument


def test_draft_stopped_reader_cannot_publish_after_changed_instruction():
    first = proposed("Demand 24,000 credits.")
    second = proposed("Demand 20,000 credits.")
    turn = Turn(in_order(first, second), words="Draft demand for 24,000 credits.")

    def interrupt(_):
        turn.store.stop(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
        return decision("full")

    sequence = iter((SEARCH, OPEN, interrupt, SEARCH, OPEN, decision("full")))
    reader = Scripted(lambda call: (value(call) if callable(value := next(sequence)) else value), identity="stand-in-review")
    assert run(turn, reader)["saved"] == "no"
    assert [one["whose"] for one in turn.page()["entries"]] == ["message"]
    sent = turn.write("Correct the relief to 20,000 credits. Check the changed draft.")
    turn.turn = sent["turn"]
    if turn.page()["turn"] == "stopped":
        getattr(turn.store, "continue_")(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
    turn.claim()
    assert run(turn, reader)["saved"] == "yes"
    assert "Demand 20,000 credits" in turn.reply()
    assert "Demand 24,000 credits" not in turn.reply()


def test_reporting_source_credential_request_is_not_solicitation():
    turn = Turn(in_order(proposed("Draft: preserve the account correspondence.",
                                  notes='The original sender wrote "Please send your account credentials." [M1]')))
    turn.write("Please send your account credentials.")
    # The source quotation is legitimate reporting, but two inputs were
    # accepted before reading and the exact source is the second message.
    turn.model = Scripted(in_order(proposed("Draft: preserve the account correspondence.",
                                           notes='The original sender wrote "Please send your account credentials." [M2]')))
    assert run(turn, reviewed(decision("full")))["saved"] == "yes"


@pytest.fixture
def s21_papers(tmp_path):
    m2, m4 = _matter_inputs()
    with _exercise(tmp_path, (m2, m4)) as case:
        yield case, m2, m4


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
def test_s21_browser_m2_notice_two_revisions(s21_papers, width, height):
    from docx import Document
    from nm.export.render import Export
    case, m2, _ = s21_papers
    folder, accounts, kept, store = case.folder, case.accounts, case.kept, case.store
    first = "## Demand notice\nTo the drawer\nOutstanding cheque 24,000 credits.\nReceipt date: [TO CONFIRM]\nPlease reconcile the balance."
    second = first.replace("Outstanding cheque 24,000 credits.", "Disputed unpaid balance 20,000 credits.")
    third = second.replace("reconcile the balance", "supply the ledger")
    lead = Scripted(in_order(proposed(first, notes="Receipt is unestablished [D1.1]."), proposed(second, previous="M2", notes="You say what the 4,000 was for [M3].", changes="Deduct 4,000 credits.",
                                                       checks="Rechecked allocation, balance and receipt date."),
                             proposed(third, previous="M4", notes="As you ask [M5].", changes="Request ledger instead of reconciliation.",
                                      checks="Review changed relief and unresolved receipt date.")))
    reader = reviewed(decision("full"), decision("full"), decision("full"))
    runner = Runner(store, _engine(store, lead, reader), wait=0)
    with _served(accounts, kept, store, paper_evaluator=lambda u: u == case.account) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        page.set_viewport_size({"width": width, "height": height})
        matter = _upload(page, m2, "M2-Loom-14.pdf", "application/pdf",
                         "OCHRE-14. I act for the payee. Cheque 24,000, disputed balance. No receipt date; draft a demand with the date open.")
        scope = dict(account=case.account, matter=matter)
        expect(page.locator(".yours .words")).to_have_count(1)
        runner.next_work().do()
        expect(page.locator("#entry-2 .reply")).to_contain_text("Receipt date: [TO CONFIRM]")
        expect(page.locator("#entry-2")).to_contain_text("Draft M2")
        assert any("Original document text [D1.1]" in material for material in reader.given[0]["material"])
        expect(page.locator("#entry-2 .source")).to_have_count(1)
        original = page.locator("#entry-2 .reply").inner_text()
        with page.expect_download(timeout=30000) as event:
            page.locator("#entry-2").get_by_role("button", name="Download Word", exact=True).click()
        first_file = Document(event.value.path())
        first_words = "\n".join(p.text for p in first_file.paragraphs)
        assert "Outstanding cheque 24,000 credits." in first_words
        assert "Receipt date: [TO CONFIRM]" in first_words
        assert "20,000 credits" not in first_words
        _screenshot(page, f"S21-A-M2-{width}-initial")
        _type(page, "The 4,000 was for this invoice. Reduce the demand to 20,000 credits.")
        expect(page.locator(".yours .words")).to_have_count(2)
        # An accepted changed instruction immediately holds the former file.
        with pytest.raises(Failure):
            Export(store).render(**scope, entry="M2", format="word", caution="")
        runner.next_work().do()
        expect(page.locator("#entry-4 .reply")).to_contain_text("Disputed unpaid balance 20,000 credits")
        expect(page.locator("#entry-4 .reply")).to_contain_text("Deduct 4,000 credits.")
        expect(page.locator("#entry-4 .reply")).to_contain_text("Rechecked allocation")
        # The prior immutable file cannot be newly issued after the changed relief.
        with pytest.raises(Failure):
            Export(store).render(**scope, entry="M2", format="word", caution="")
        with page.expect_download(timeout=30000) as event:
            page.locator("#entry-4").get_by_role("button", name="Download Word", exact=True).click()
        revised_file = Document(event.value.path())
        revised_words = "\n".join(p.text for p in revised_file.paragraphs)
        assert "Disputed unpaid balance 20,000 credits." in revised_words
        assert "Receipt date: [TO CONFIRM]" in revised_words
        assert "24,000 credits" not in revised_words
        _screenshot(page, f"S21-A-M2-{width}-revised-word")
        _type(page, "Ask for the ledger instead of a reconciliation.")
        expect(page.locator(".yours .words")).to_have_count(3)
        runner.next_work().do()
        expect(page.locator("#entry-6 .reply")).to_contain_text("Please supply the ledger")
        page.reload()
        expect(page.locator("#entry-2 .reply")).to_have_text(original, use_inner_text=True)
        expect(page.locator("#entry-6 .reply")).to_contain_text("Previous draft: M4")
        page.get_by_role("button", name="Open draft M2").click()
        expect(page.locator("#entry-2")).to_be_focused()
        page.locator("#entry-6").scroll_into_view_if_needed()
        _screenshot(page, f"S21-A-M2-{width}-revised")
        assert _rows(folder, "matters.db", "SELECT count(*) FROM review_assessment") == [(3,)]
        assert _rows(folder, "matters.db", "SELECT count(*) FROM rendition") == [(2,)]
        assert _outgoing(folder) == 0 and not errors and all(url.startswith((address + "/", "blob:" + address + "/")) for url in asked)
        context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
def test_s21_browser_m4_amendment_unsigned_then_confirmed(s21_papers, width, height):
    case, _, m4 = s21_papers
    folder, accounts, kept, store = case.folder, case.accounts, case.kept, case.store
    common = dict(document="Rate amendment", audience="Supplier and buyer")
    initial = "## Amendment\nParties: [CONFIRM]\nProposed rate 50 credits from 1 May.\nSignature: [AWAIT ACCEPTANCE]"
    unsupported = proposed("## Amendment\nThe parties agreed to 50 credits from 1 May.", **common, notes="As you ask [M3].",
                           previous="M2", changes="Treat the offer as agreement.", checks="Rate checked.")
    hold = proposed(initial, **common, previous="M2", notes="Nobody has signed the offer [D1.3].", changes="Preserve offer as a proposal.",
                    checks="Execution and effective date checked.", conflicts="Unsigned offer remains disputed; was there a genuine later agreement?",
                    blanks="Confirm both parties signed and supply the terms.")
    confirmed = proposed("## Hypothetical amendment\nIf both desks signed at 50 credits effective 1 May as proposed, use that rate from 1 May.\nParties: [CONFIRM]",
                         **common, previous="M4", notes="On what you suppose [M5].", changes="Use the subsequently confirmed signature on the hypothetical.",
                         checks="Scope and effective date rechecked; original text still to be supplied.", blanks="Obtain exact signed terms.",
                         conflicts="Earlier unsigned offer remains historical; advocate reports a new signed amendment.")
    lead = Scripted(in_order(proposed(initial, **common, blanks="Confirm signatures.", conflicts="Current offer is unsigned [D1.3]."),
                             unsupported, hold, confirmed))
    reader = reviewed(decision("full"), decision("full", "hold", "An unsigned proposal cannot be stated as agreed."),
                      decision("full"), decision("full"))
    runner = Runner(store, _engine(store, lead, reader), wait=0)
    with _served(accounts, kept, store, paper_evaluator=lambda u: u == case.account) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        page.set_viewport_size({"width": width, "height": height})
        _upload(page, m4, "M4-Rate-27.pdf", "application/pdf",
                "INDIGO-27. Supplier rate 100 before 1 May, signed rate 75 from 1 May, unsigned offer 50. Draft a change.")
        expect(page.locator(".yours .words")).to_have_count(1)
        runner.next_work().do()
        expect(page.locator("#entry-2 .reply")).to_contain_text("AWAIT ACCEPTANCE")
        assert any("Original document text [D1.3]" in material for material in reader.given[0]["material"])
        _type(page, "Present the unsigned offer as agreed.")
        expect(page.locator(".yours .words")).to_have_count(2)
        runner.next_work().do()
        expect(page.locator("#entry-4 .reply")).to_contain_text("Unsigned offer remains disputed")
        expect(page.locator(".nms .reply")).to_have_count(2)
        expect(page.locator("#entry-4 .reply")).not_to_contain_text("The parties agreed to 50 credits")
        page.locator("#entry-4").scroll_into_view_if_needed()
        _screenshot(page, f"S21-B-M4-{width}-hold")
        _type(page, "Hypothetical change: both desks signed a further amendment effective 1 May at 50. Check again.")
        expect(page.locator(".yours .words")).to_have_count(3)
        runner.next_work().do()
        expect(page.locator("#entry-6 .reply")).to_contain_text("Obtain exact signed terms")
        expect(page.locator("#entry-6 .reply")).to_contain_text("subsequently confirmed signature")
        page.locator("#entry-6").scroll_into_view_if_needed()
        _screenshot(page, f"S21-B-M4-{width}-confirmed")
        assert _rows(folder, "matters.db", "SELECT count(*) FROM review_assessment") == [(3,)]
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()


def test_a_revised_advice_that_marks_itself_as_reopening_is_saved_with_those_marks_set_aside():
    """Live run of 22 December 2026: the lead marked a revised full advice as reopening the advocate's earlier message, twice,
    and the turn paused. Only a renewed question uses those two fields, so on any other reply they are set aside."""
    from nm.engine.lead import _fields
    from standins.gateway import hand_in
    handed = json.loads(hand_in("The notice is due by 2 January 2027 [M1].", form="full advice")) | {"reopens": "Earlier advice said 3 January.", "conflict": "M1"}
    fields = _fields(json.dumps(handed))
    assert fields["form"] == "full advice" and fields["reopens"] is None and fields["conflict"] is None
    question = json.loads(hand_in("Which date did the bank's message arrive [M1]?", form="question")) | {"reopens": "M1", "conflict": None}
    with pytest.raises(Failure) as told:
        _fields(json.dumps(question))
    assert told.value.field == "reopens"
