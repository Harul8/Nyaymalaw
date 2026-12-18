"""S8 actual typed queries, locally verified invented holdings and rendered source history."""
import pytest
from playwright.sync_api import expect, sync_playwright

from nm.authority_sources import Library
from standins.gateway import Scripted, asks, hand_in, in_order
from tests.authority_sources.small_library import make, Meanings
from tests.test_s34_browser import exercise, write, run
from tests.test_s2_invariants import disk, _served, _screenshot, _outgoing


def _read(name, provision):
    return asks(("read_exactly", {"act": name, "provision": provision}))


def _search(looking_for, **scope):
    return asks(("search_the_library", {"looking_for": looking_for, **scope}))


def _open_source(page, position, words, shot):
    reply = page.locator(".nms .reply").nth(position)
    reply.locator(".source").click()
    pane = page.get_by_role("complementary")
    expect(pane).to_contain_text(words)
    expect(page.locator("#reading-title")).to_contain_text("recorded edition")
    assert page.locator("#reading-title").get_attribute("title").startswith("library-")
    edition = page.locator("#reading-title").get_attribute("title")
    _screenshot(page, shot)
    page.get_by_role("button", name="Close", exact=True).click()
    return edition


@pytest.mark.browser
def test_s8_m1_current_edition_and_historical_citation(disk, tmp_path):
    folder, _, accounts, kept, store, _ = disk
    first, second = tmp_path / "e1", tmp_path / "e2"
    make(first)
    make(second, revised=True)
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, outside, errors = exercise(address, browser)
        write(page, "AMBER-41. For this invented lease notice, show the original edition of the rule.")
        expect(page.locator(".yours .words")).to_have_count(1)
        old = Scripted(in_order(_read("Leases Act", "12"),
                               hand_in('Invented exercise only. The first source says "must be in writing" [P1].')))
        run(store, old, Library(store, first, meaning=Meanings()), 20)
        expect(page.locator(".nms .reply")).to_have_count(1)
        previous_edition = _open_source(page, 0, "must be in writing", "S8-A-original")
        write(page, "Now open the revised edition and identify the exception.")
        expect(page.locator(".yours .words")).to_have_count(2)
        revised = Scripted(in_order(_read("Leases Act", "12"), hand_in(
            'Invented exercise only. The revised text says "may be spoken, except for a disputed receipt" [P2].')))
        run(store, revised, Library(store, second, meaning=Meanings()), 20)
        expect(page.locator(".nms .reply")).to_have_count(2)
        assert _open_source(page, 1, "except for a disputed receipt", "S8-A-revised") != previous_edition
        page.reload()
        expect(page.locator(".nms .reply")).to_have_count(2)
        assert _open_source(page, 0, "must be in writing", "S8-A-history") == previous_edition
        with kept._database.reading() as db:
            assert db.execute("SELECT count(DISTINCT library) FROM passage WHERE kind='P'").fetchone()[0] == 2
        assert not outside and not errors and _outgoing(folder) == 0
        context.close()


@pytest.mark.browser
def test_s8_m8_unavailable_empty_and_recovered_search(disk, tmp_path):
    folder, _, accounts, kept, store, _ = disk
    local = tmp_path / "library"
    make(local)
    lineage = local / ".nm" / "retrieval" / "judgments.lineage.json"
    temporarily = lineage.with_suffix(".unavailable")
    lineage.rename(temporarily)
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, outside, errors = exercise(address, browser)
        write(page, "PINE-58. In this invented answer-book inquiry, inspect the judgment source and explain any gap.")
        expect(page.locator(".yours .words")).to_have_count(1)
        missing = Scripted(in_order(_search("answer book record", kind="judgments"),
                                   hand_in("Invented exercise only. The requested judgment collection could not be searched. Its availability is unknown.")))
        run(store, missing, Library(store, local, meaning=Meanings()), 20)
        expect(page.locator(".nms .reply")).to_contain_text("could not be searched")
        assert "could not be read" in str(missing.given[-1]["rounds"])
        _screenshot(page, "S8-B-unavailable")
        temporarily.rename(lineage)
        write(page, "Repeat the source check, also test the empty historical period and reopen the invented control.")
        expect(page.locator(".yours .words")).to_have_count(2)
        restored = Scripted(in_order(
            _search("answer book record", kind="judgments", from_year=1800, to_year=1801),
            _read("Courts Code", "Order 39, Rule 1"),
            hand_in('Invented exercise only. The completed historical search found no result in that scope. The separate test provision says "keep things as they are" [P1].')))
        run(store, restored, Library(store, local, meaning=Meanings()), 20)
        expect(page.locator(".nms .reply")).to_have_count(2)
        expect(page.locator(".nms .reply").nth(1)).to_contain_text("completed historical search")
        assert "nothing was found" in str(restored.given[-1]["rounds"]) and "judgments, by words: empty" in str(restored.given[-1]["rounds"])
        _open_source(page, 1, "keep things as they are", "S8-B-recovered")
        assert not outside and not errors and _outgoing(folder) == 0
        context.close()
