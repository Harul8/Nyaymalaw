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
    """Right-click the matter open now and choose Delete."""
    show_recent(page)
    page.locator("#matters a[aria-current]").click(button="right")
    page.get_by_role("menuitem", name="Delete this matter").click()


def open_board(page: Page) -> None:
    """On a narrow screen the matter board opens from its own button; on a wide one it is already beside the conversation."""
    if page.viewport_size["width"] < 992:
        if not page.evaluate("document.body.classList.contains('board-open')"):
            page.locator("#board-toggle").click()
    expect(page.locator("#board")).to_be_visible()


def close_board(page: Page) -> None:
    """Back to the conversation from the board, where it lies over the conversation on a narrow screen."""
    if page.evaluate("document.body.classList.contains('board-open')"):
        page.get_by_role("button", name="Back to the conversation").click()
    expect(page.get_by_label("Write to NM")).to_be_visible()
