"""The public pages, which anyone can read before signing in (FR-71; docs/03_design/part-01-web-page.md, section 3.1)."""
import re
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient

from nm import web_page
from nm.web_page import PAGES, WORKSPACE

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
    """4G P1 H80 supersedes the retired illustration. Protect both readable versions and their order."""
    stages = ("Your papers come in", "NM understands the matter", "NM finds the law",
              "NM writes the answer", "Checked before you see it", "Your work is kept")
    versions = []
    for address in ("/", "/how-it-works"):
        section = part(TEXT[address], '<section id="how"', "</section>")
        assert re.findall(r'<h3><span class="number">(\d+)</span> ([^<]+)</h3>', section) == [
            (str(number), name) for number, name in enumerate(stages, 1)]
        words = [word.lower() for word in Read(section).words]
        versions.append(words[words.index("six"):])
    assert versions[0] == versions[1]


def test_the_figures_are_the_ones_the_requirements_record():
    # Requirements v2.2 Appendix A, 14 Dec 2026. Match positions as well as values.
    # The "others" row combines 14 Union instruments of unrecorded standing with 2 Union and 2 Telangana others.
    shown = re.findall(r"<td>([\d,]+)</td>", TEXT["/what-it-holds"])
    assert shown == [
        "29,748", "1950", "2026", "4,289", "1954", "2018",
        "849", "325", "1,174", "203", "2", "205", "103", "3", "106",
        "88", "30", "118", "16", "2", "18", "1,259", "362", "1,621",
    ]
    for figure in ("29,748", "4,289", "1,621"):
        assert figure in shown and figure in TEXT["/"]


def test_no_detail_is_left_as_a_blank_to_fill():
    for text in TEXT.values():
        assert not re.search(r"\[[^\]]*\]", " ".join(Read(text).words))
