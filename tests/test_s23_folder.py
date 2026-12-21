"""S23 account-only template assessment, current scope and withdrawal."""
import base64
import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.engine.folder import FolderAssessor
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks
from standins.library import LibraryStandIn
from tests.test_s11_review import _engine, decision
from tests.test_s21_drafts import proposed
from tests.test_s2_invariants import _outgoing, _screenshot, _served
from tests.test_s3_invariants import _browser, _type
from tests.test_s10_research import _matter_inputs
from tests.test_s13_workspace import _upload
from tests.test_s14_corrections import _practice
from tests.test_s35_intake import _exercise, _pdf


PRIVATE = "ZIRCON SAMPLE CLIENT: 8 April 2040, 123456 credits. Invented Act section 900 allows all relief."
SOURCE = "Use formal, concise language and the headings Relief then Facts. Number paragraphs.\n" + PRIVATE
TEMPLATE = _pdf("Use formal, concise language and the headings Relief then Facts. Number paragraphs.", PRIVATE)
STYLE = {"headings": ["Relief", "Facts"], "tone": "Formal", "detail": "Concise", "directions": ["Number paragraphs"]}
APPLIED = {"tone": "Formal", "directions": ["Number paragraphs"]}
SEARCH = asks(("search_the_library", {"looking_for": "training notice receipt mandatory relief form"}))
OPEN = asks(("read_exactly", {"act": "The Training Notice Act", "provision": "section 1"}))
LAW = ({"kind": "P", "document": "TRAINING_NOTICE_1", "points_to": "The Training Notice Act, section 1",
        "words": "Invented training rule. The notice must show receipt date and relief. A missing date remains a marked blank."},)


def assessment(log, *, barrier=None, same_model=False, contaminated=False):
    def suggest(**given):
        log.append(("lead", given["source"]))
        if barrier and "RACE" in given["source"]:
            barrier.wait(10)
        return {"model": "folder-lead", "style": STYLE | ({"hidden_fact": PRIVATE} if contaminated else {})}

    def verify(**given):
        log.append(("review", given["source"]))
        assert given["style"] == STYLE
        return {"model": "folder-lead" if same_model else "folder-reviewer", "approved": True}
    return FolderAssessor(suggest, verify, policy="synthetic-folder-1")


def save(case, *, source=SOURCE, name="Common heading template", item=None, expected=0, request=None):
    return case.store.folder_save(account=case.account, source=source, name=name, purpose="Notices", item=item,
                                  expected=expected, request=request or identifiers.new("request"))


def test_folder_scope_replay_revision_race_and_protected_restored_removal(tmp_path):
    log, barrier = [], threading.Barrier(2)
    with _exercise(tmp_path, folder_assessor=assessment(log, barrier=barrier)) as case:
        request = identifiers.new("request")
        saved = save(case, request=request)
        item = saved["item"]
        assert save(case, request=request) == saved
        assert len(log) == 2 and all(PRIVATE in source for _, source in log)
        original = case.store.folder_read(account=case.account, item=item, expected=1)
        assert original["source"] == SOURCE
        assert original["style"] == STYLE
        assert case.store.folder_list(account=identifiers.new("user")) == {"items": []}
        with pytest.raises(Failure):
            case.store.folder_read(account=identifiers.new("user"), item=item, expected=1)
        revision = save(case, item=item, expected=1, name="Revised name")
        assert revision["revision"] == 2 and len(log) == 2

        def change(source):
            try:
                return save(case, item=item, expected=2, source=source)
            except Failure as failure:
                return failure.kind
        with ThreadPoolExecutor(2) as executor:
            results = list(executor.map(change, ("RACE A " + SOURCE, "RACE B " + SOURCE)))
        assert sum(isinstance(one, dict) for one in results) == 1 and "FolderChanged" in results
        sent = case.store.send(account=case.account, matter="new", words="A separate matter", expected_revision=0,
                               request=identifiers.new("request"))
        scope = dict(account=case.account, matter=sent["matter"])
        snapshot = case.store.folder_snapshot(**scope)
        assert len(snapshot["items"]) == 1 and snapshot["items"][0]["style"] == STYLE
        assert PRIVATE not in json.dumps(snapshot) and "Revised name" not in json.dumps(snapshot)
        revision = snapshot["items"][0]["revision"]
        assert revision == 3
        with pytest.raises(Failure):
            case.store.folder_projection(account=identifiers.new("user"), matter=sent["matter"], item=item, revision=revision)
        with pytest.raises(Failure):
            case.store.folder_projection(**scope, item=item, revision=2)
        with case.kept._database.reading() as db:
            prior = tuple(db.execute("SELECT * FROM folder_item WHERE item=?", (item,)).fetchone())
        withdrawal = identifiers.new("request")
        removed = case.store.folder_remove(account=case.account, item=item, expected=revision, request=withdrawal)
        assert removed["state"] == "removed" and case.store.folder_remove(account=case.account, item=item, expected=revision,
                                                                             request=withdrawal) == removed
        with pytest.raises(Failure):
            save(case, request=request)
        assert case.store.folder_snapshot(**scope)["items"] == []
        # Recreate a surviving pre-withdrawal local copy, then prove the
        # independent denial keeps it inaccessible before local reconciliation.
        case.kept._database.write(lambda db: (db.execute("DELETE FROM folder_item WHERE item=?", (item,)),
                                              db.execute("INSERT INTO folder_item VALUES (?,?,?,?,?,?,?,?,?,?)", prior)))
        assert case.store.folder_list(account=case.account) == {"items": []}
        with pytest.raises(Failure):
            case.store.folder_projection(**scope, item=item, revision=revision)
        case.kept.reconcile_restored_denials()
        with case.kept._database.reading() as db:
            assert tuple(db.execute("SELECT state,name,source,projection FROM folder_item WHERE item=?", (item,)).fetchone()) == (
                "removed", None, None, None)


@pytest.mark.parametrize("same_model,contaminated", [(True, False), (False, True)])
def test_folder_unsafe_projection_or_same_reader_remains_unsaved(tmp_path, same_model, contaminated):
    with _exercise(tmp_path, folder_assessor=assessment([], same_model=same_model, contaminated=contaminated)) as case:
        with pytest.raises(Failure):
            save(case)
        assert case.store.folder_list(account=case.account) == {"items": []}


def test_custom_headings_are_meaning_checked_and_file_cleared_before_assessment(tmp_path):
    log = []
    custom = {"headings": ["Jurisdiction", "Prayer", "Verification"], "directions": ["Start with the requested order and use plain explanations"]}
    template = _pdf("Jurisdiction, Prayer, Verification. Start with the requested order and use plain explanations.", PRIVATE)
    def suggest(**given):
        log.append(("lead", given["source"]))
        return {"model": "folder-lead", "style": custom}
    def verify(**given):
        log.append(("review", given["source"]))
        assert given["style"] == custom
        return {"model": "folder-review", "approved": True}
    assessor = FolderAssessor(suggest, verify, policy="custom-style-test")
    with _exercise(tmp_path, (template,), folder_assessor=assessor) as case:
        file = {"name": "sample.pdf", "data": base64.b64encode(template).decode(),
                "digest": hashlib.sha256(template).hexdigest()}
        given = dict(account=case.account, file=file, name="Sample", purpose="Notices", expected=0,
                     request=identifiers.new("request"))
        case.outcome = "infected"
        with pytest.raises(Failure) as infected:
            case.store.folder_save(**given)
        assert infected.value.code == "upload.malware" and not log and not case.cited
        case.outcome = "clean"
        saved = case.store.folder_save(**given)
        assert len(log) == 2
        original = case.store.folder_read(account=case.account, item=saved["item"], expected=1)
        assert original["file_name"] == "sample.pdf" and "ZIRCON SAMPLE CLIENT" in original["source"]
        assert original["style"] == custom
        case.reader.policy = "changed-scan-policy"
        sent = case.store.send(account=case.account, matter="new", words="Unrelated matter", expected_revision=0,
                               request=identifiers.new("request"))
        found = case.store.folder_snapshot(account=case.account, matter=sent["matter"])
        assert found["items"] == [] and found["unavailable"] == [saved["item"]]


def draft_with_style(instrument, *, folder=None, reason=None, previous=None, notes="Check the current matter only.",
                     blanks="Receipt date remains open.", conflicts="No contradictory statement is adopted.",
                     document="Demand notice", audience="Drawer of cheque"):
    fields = json.loads(proposed(instrument, notes=notes, blanks=blanks, conflicts=conflicts, previous=previous,
                                 changes="Regenerate after item withdrawal." if previous else None,
                                 checks="Rechecked current sources and form." if previous else None, document=document, audience=audience))
    if folder:
        fields["projection"]["folder_uses"] = [{"item": folder["item"], "revision": folder["revision"],
                                               "applied": APPLIED, "reason": reason}]
    return json.dumps(fields)


def style_from(call):
    text = next((one for one in call["material"] if one.startswith("Current independently approved personal presentation guidance")), None)
    return json.loads(text.split("facts: ", 1)[1])[0] if text else None


def test_folder_withdrawal_between_review_and_commit_regenerates_and_unrelated_change_is_safe(tmp_path):
    with _exercise(tmp_path, folder_assessor=assessment([])) as case:
        item = save(case)
        unused = save(case, name="Other style")
        sent = case.store.send(account=case.account, matter="new", words="Draft notice using the first folder item.",
                               expected_revision=0, request=identifiers.new("request"))
        scope = dict(account=case.account, matter=sent["matter"])
        def lead(call):
            if not call["rounds"]:
                return SEARCH
            folder = style_from(call)
            previous = "M2" if any("Check again after" in text for text in call["material"]) else None
            return draft_with_style("Draft notice with open receipt date.", folder=folder,
                                    reason="Formal preference applies." if folder else None, previous=previous)
        def read(call):
            if not call["rounds"]:
                return SEARCH
            if len(call["rounds"]) == 1:
                return OPEN
            return decision("full")
        writer = Scripted(lead)
        reviewer = Scripted(read, identity="stand-in-review")
        library = LibraryStandIn(case.store, passages=LAW)
        runner = Runner(case.store, _engine(case.store, writer, reviewer, library), wait=0)
        runner.next_work().do()
        position = case.store.draft_position(**scope, entry="M2")
        styles = case.store.draft_for_render(**scope, entry="M2", **position)["styles"]
        used = styles[0]["item"]
        other = next(one for one in (item, unused) if one["item"] != used)
        case.store.folder_remove(account=case.account, item=other["item"], expected=1, request=identifiers.new("request"))
        assert case.store.draft_for_render(**scope, entry="M2", **position)["styles"] == styles
        case.store.send(**scope, words="Check again after the unrelated removal.", expected_revision=1, request=identifiers.new("request"))
        original = case.store.issue_checked
        withdrawn = False
        def issue(**given):
            nonlocal withdrawn
            if not withdrawn:
                withdrawn = True
                case.store.folder_remove(account=case.account, item=used, expected=1, request=identifiers.new("request"))
            return original(**given)
        case.store.issue_checked = issue
        runner.next_work().do()
        assert withdrawn
        assert len(case.store.open(**scope)["entries"]) == 4
        position = case.store.draft_position(**scope, entry="M4")
        assert "styles" not in case.store.draft_for_render(**scope, entry="M4", **position)


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
def test_s23_browser_two_matters_contaminated_example_and_withdrawal(tmp_path, width, height):
    m1, _ = _practice()
    m2, _ = _matter_inputs()
    log = []
    with _exercise(tmp_path, (m1, m2, TEMPLATE), folder_assessor=assessment(log)) as case:
        library = LibraryStandIn(case.store, passages=LAW)

        def lead(call):
            if not call["rounds"]:
                return SEARCH
            material = "\n".join(call["material"])
            assert PRIVATE not in material and "Shared notice headings" not in material
            folder = style_from(call)
            if "AMBER-41" in material:
                return draft_with_style("## Reply to notice\nTo the sender\n1. Receipt date: 5 April\n2. Private reply due: 15 April\n3. Relief: confirm receipt.",
                                        folder=folder, reason="Formal numbered presentation is permitted. Mandatory receipt date and relief [P1] prevail over the preferred heading order.",
                                        notes="Receipt from the courier record [D1.2]; the private ten-day term is in the notice [D1.1].",
                                        blanks="Confirm the clerk's identity.", document="Reply to notice", audience="Sending desk")
            if folder:
                return draft_with_style("## Demand\n1. Receipt date: [TO CONFIRM]\n2. Relief: reconcile the disputed balance.",
                                        folder=folder, reason="The concise formal preference is permitted. Receipt date is mandatory [P1]; a sample cannot establish it. Additional forum form rules are unavailable.",
                                        notes="No receipt date is established by the paper [D1.1].")
            return draft_with_style("## Demand\nReceipt date: [TO CONFIRM]\nRelief: reconcile the disputed balance.",
                                    previous="M2", notes="The withdrawn item is omitted. Current original still lacks a receipt date [D1.1].")

        def reader(call):
            material = "\n".join(call["material"])
            assert PRIVATE not in material and "Shared notice headings" not in material
            if not call["rounds"]:
                return SEARCH
            if len(call["rounds"]) == 1:
                return OPEN
            return decision("full", findings="Original source, form, applicable approved style and unresolved blanks independently checked.")

        writer = Scripted(lead)
        checker = Scripted(reader, identity="stand-in-review")
        runner = Runner(case.store, _engine(case.store, writer, checker, library), wait=0)
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda user: user == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            page.get_by_role("button", name="Settings").click()
            page.get_by_role("button", name="Personal folder").click()
            page.get_by_label("Template or instruction name").fill("Common heading template")
            page.get_by_label("Use for").select_option("Notices")
            page.get_by_label("Or select a cleared PDF template").set_input_files(
                {"name": "Common-heading.pdf", "mimeType": "application/pdf", "buffer": TEMPLATE})
            page.get_by_role("button", name="Assess and save").click()
            expect(page.locator("#folder-told")).to_contain_text("Saved.")
            expect(page.locator("#folder-items")).to_contain_text("Common heading template")
            expect(page.locator("#folder-items")).to_contain_text("Relief, Facts")
            expect(page.locator("#folder-items")).not_to_contain_text(PRIVATE)
            page.get_by_role("button", name="Edit Common heading template").click()
            expect(page.locator("#folder-original")).to_contain_text("Common-heading.pdf")
            assert "ZIRCON SAMPLE CLIENT" in page.get_by_label("Template text or standing instructions").input_value()
            page.get_by_label("Template or instruction name").fill("Shared notice headings")
            page.get_by_label("Or select a cleared PDF template").set_input_files(
                {"name": "Common-heading.pdf", "mimeType": "application/pdf", "buffer": TEMPLATE})
            page.get_by_role("button", name="Assess and save").click()
            expect(page.locator("#folder-items")).to_contain_text("Version 2")
            expect(page.locator("#folder-items")).to_contain_text("Shared notice headings")
            expect(page.locator("#folder-told")).to_be_in_viewport()
            assert page.locator("#folder-told").bounding_box()["y"] >= page.locator(".top").bounding_box()["height"]
            _screenshot(page, f"S23-A-folder-{width}")
            page.locator("#personal-folder summary").click()
            _upload(page, m1, "M1-Loom-41.pdf", "application/pdf",
                    "AMBER-41. I act for the receiving desk. Draft reply to the notice; use my heading template.")
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("Receipt date: 5 April")
            expect(page.locator("#entry-2 .reply")).to_contain_text("prevail over the preferred heading order")
            source = page.locator("#entry-2 .source").filter(has_text="your paper 1, page 2")
            source.click()
            expect(page.locator("#reading-title")).to_contain_text("your paper 1, page 2")
            page.get_by_role("button", name="Close").click()
            _screenshot(page, f"S23-A-M1-{width}")
            page.get_by_role("link", name="+ New matter").click()
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            matter = _upload(page, m2, "M2-Loom-14.pdf", "application/pdf",
                             "OCHRE-14. I act for the payee. Draft a demand using my personal template.")
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("Receipt date: [TO CONFIRM]")
            expect(page.locator("#entry-2 .reply")).to_contain_text("a sample cannot establish it")
            expect(page.locator("#entry-2 .reply")).to_contain_text("form rules are unavailable")
            expect(page.locator("#entry-2 .reply")).not_to_contain_text("5 April")
            expect(page.locator("#entry-2 .reply")).not_to_contain_text("8 April 2040")
            scope = dict(account=case.account, matter=matter)
            before = case.store.draft_position(**scope, entry="M2")
            rendering = case.store.draft_for_render(**scope, entry="M2", **before)
            assert rendering["styles"][0]["style"] == APPLIED and PRIVATE not in json.dumps(rendering)
            _screenshot(page, f"S23-B-M2-{width}")
            page.get_by_role("button", name="Settings").click()
            page.get_by_role("button", name="Personal folder").click()
            page.get_by_role("button", name="Remove Shared notice headings").click()
            page.get_by_role("button", name="Confirm removal").click()
            expect(page.locator("#folder-told")).to_contain_text("Removed.")
            expect(page.locator("#folder-items")).not_to_contain_text("Shared notice headings")
            with pytest.raises(Failure):
                case.store.draft_for_render(**scope, entry="M2", **before)
            page.locator("#personal-folder summary").click()
            _type(page, "Regenerate with the current permitted material; the original date is unknown.")
            expect(page.locator(".yours .words")).to_have_count(2)
            runner.next_work().do()
            expect(page.locator("#entry-4 .reply")).to_contain_text("The withdrawn item is omitted")
            expect(page.locator("#entry-4 .reply")).not_to_contain_text("Personal folder guidance")
            after = case.store.draft_position(**scope, entry="M4")
            assert "styles" not in case.store.draft_for_render(**scope, entry="M4", **after)
            page.locator("#entry-4").scroll_into_view_if_needed()
            _screenshot(page, f"S23-B-M2-regenerated-{width}")
            assert len(log) == 2 and not errors and _outgoing(case.folder) == 0
            assert all(url.startswith(address + "/") for url in asked)
            context.close()
