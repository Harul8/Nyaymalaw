"""The public pages, which anyone can read before signing in (FR-71; docs/03_design/part-01-web-page.md, section 3.1)."""
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nm import web_page
from nm.web_page import PAGES, WORKSPACE

DOCS = Path(__file__).resolve().parents[2] / "docs"
PUBLIC = {address: web_page.FILES[name] for address, name in PAGES.items() if address != WORKSPACE}
TEXT = {address: path.read_text(encoding="utf-8") for address, path in PUBLIC.items()}


class Read(HTMLParser):
    """What a page holds: its words, the places in it that a link can lead to, and where its own links lead."""

    def __init__(self, text: str):
        super().__init__()
        self.words, self.places, self.links = [], set(), []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        given = dict(attrs)
        assert "style" not in given and not any(name.startswith("on") for name in given), "the content policy would refuse it"
        self.places.add(given.get("id"))
        if tag == "a":
            self.links.append(given["href"])

    def handle_data(self, data):
        self.words += data.split()


def part(text: str, start: str, end: str) -> str:
    return text[text.index(start):text.index(end, text.index(start))]


def test_home_is_the_first_page_and_each_page_is_served(whole):
    with TestClient(whole("http://testserver", working=False).app) as web:
        for address in PUBLIC:
            answer = web.get(address)
            assert answer.status_code == 200 and answer.text == TEXT[address] and not answer.headers.get("set-cookie")
        assert "<h1>Research, advice and drafts" in web.get("/").text and "Continue with Google" in web.get(WORKSPACE).text


@pytest.mark.parametrize("address", PUBLIC)
def test_every_link_leads_somewhere_on_this_website(address):
    for link in Read(TEXT[address]).links:
        page, _, place = link.partition("#")
        assert (page or address) in PAGES, link
        assert not place or place in Read(TEXT[page or address]).places, link
    assert "//" not in TEXT[address], "nothing comes from another website"


def test_what_frames_the_pages_is_the_same_on_every_one():
    frames = {part(text, "<aside", "</header>").replace(' aria-current="page"', "") + part(text, "<footer", "</html>") for text in TEXT.values()}
    assert len(frames) == 1
    for address, text in TEXT.items():
        assert re.findall(r'<a href="([^"]+)" aria-current="page"', text) == ([address] if address not in ("/", "/legal") else [])


def test_how_nm_works_says_what_the_picture_in_the_design_says():
    """The picture is drawn once (part 1, section 4). The pages set out its words themselves, so that they can be read on a phone."""
    drawn = re.findall(r"<text[^>]*>([^<]*)</text>", (DOCS / "img" / "03-how-nm-works.svg").read_text(encoding="utf-8"))
    picture = " ".join(drawn).lower().split()
    for address in ("/", "/how-it-works"):
        page = [word.lower() for word in Read(part(TEXT[address], '<section id="how"', "</section>")).words]
        assert page[page.index("six"):] == picture[picture.index("six"):]


def test_the_figures_are_the_ones_the_requirements_record():
    text = (DOCS / "01_requirements.md").read_text(encoding="utf-8")
    recorded = {figure.replace("–", " ") for figure in re.findall(r"\d[\d,]*", text[text.index("## Appendix A"):])}
    shown = re.findall(r"<td>([\d,]+)</td>", TEXT["/what-it-holds"])
    others = {"16", "18"}  # The 14 Acts whose standing is not recorded, and the 4 others, stand in one row.
    assert len(shown) == 24 and set(shown) - others <= recorded
    for figure in ("29,748", "4,289", "1,621"):
        assert figure in shown and figure in TEXT["/"]


def test_no_detail_is_left_as_a_blank_to_fill():
    for text in TEXT.values():
        assert not re.search(r"\[[^\]]*\]", " ".join(Read(text).words))
