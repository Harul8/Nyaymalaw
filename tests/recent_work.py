"""Moves through the Recent work tab, as an advocate makes them (the owner's word, 21 December 2026).

The matters are listed only while the tab is open, beside the chosen matter to read; Resume returns to it as a conversation, and a
matter's Delete opens with a right click on its name.
"""
from __future__ import annotations

from playwright.sync_api import Locator, Page, expect


def show_recent(page: Page) -> None:
    tab = page.locator("#open-recent")
    if tab.get_attribute("aria-pressed") != "true":
        tab.click()
    expect(page.locator("#recent")).to_be_visible()


def hide_recent(page: Page) -> None:
    tab = page.locator("#open-recent")
    if tab.get_attribute("aria-pressed") == "true":
        tab.click()


def choose_matter(page: Page, link: Locator) -> None:
    """Open the matter from the list and resume it as a conversation."""
    show_recent(page)
    link.click()
    page.locator("#resume").click()


def expect_listed(page: Page, link: Locator) -> None:
    show_recent(page)
    expect(link).to_be_visible()
    hide_recent(page)


def delete_from_list(page: Page) -> None:
    """Right-click the matter open now and choose Delete. It is found by its address: the list takes a moment to mark it as the open one."""
    show_recent(page)
    page.locator(f'#matters a[href="{page.evaluate("location.hash")}"]').click(button="right")
    page.get_by_role("menuitem", name="Delete this matter").click()


def open_board(page: Page) -> None:
    """The matter board is always the left pane; where it is collapsed, expand it as a person would."""
    if page.evaluate("document.body.classList.contains('board-folded')"):
        page.get_by_role("button", name="Expand the matter board").click()
    expect(page.locator("#board-body")).to_be_visible()


def close_board(page: Page) -> None:
    """On a phone the expanded board lies over the conversation: collapse it to get back."""
    if page.viewport_size["width"] < 640 and not page.evaluate("document.body.classList.contains('board-folded')"):
        page.get_by_role("button", name="Collapse the matter board").click()
    expect(page.get_by_label("Write to NM")).to_be_visible()
