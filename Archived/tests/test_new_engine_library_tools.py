"""The library's tools as every agent reads them (Revamped build plan R4.3; D498 (3), D499; 9 Dec 2026).

A recording stand-in proves each request is run exactly as asked; the stand-in library of tests/test_new_engine_library.py (invented
Acts and judgments in the production store columns, nothing of Indian law) proves real results read in the approved words."""
import pytest

from nm.engine import instructions as words
from nm.engine.library import (
    NOTES,
    PAGE,
    CitingEvidence,
    Contents,
    LawUnavailable,
    Note,
    Piece,
    Refused,
    Result,
    Shown,
    Treatment,
)
from nm.engine.library_tools import LibraryTools, from_json, merge, note, render, show, to_json
from tests.test_new_engine_library import (  # noqa: F401  (the stand-in library's fixtures)
    X,
    library,
    parts,
    treated_library,
)


class Recording:
    """A library that records what it was asked and answers with nothing found, or with what it is told to raise."""

    def __init__(self, raising=None):
        self.asked, self.raising = [], raising

    def __getattr__(self, tool):
        def ask(*args, **kwargs):
            self.asked.append((tool, args, kwargs))
            if self.raising is not None:
                raise self.raising
            return Result(tool)
        return ask


def piece(text, place="", position=1, part=1):
    return Piece(position, f"c{position}.{part}", text, place, part)


LATER = Shown("J2", "judgment", "Meera Iyer v State of Example", (piece("We are unable to agree with it.", "31"),),
              court="High Court of Example", year="2011", citation="(2011) 4 EXL 77")


def test_the_tools_are_the_eight_approved_in_their_order():
    tools = LibraryTools(Recording())
    assert [tool.name for tool in tools.definitions] == list(words.LIBRARY_TOOLS)
    assert [tool.description for tool in tools.definitions] == [tool["description"] for tool in words.LIBRARY_TOOLS.values()]


@pytest.mark.parametrize(("name", "arguments", "expected"), [
    ("search_by_meaning", {"text": "notice to quit", "where": "acts", "acts": ["The Example Act"], "page": 3},
     ("meaning", ("notice to quit",), {"where": "acts", "acts": ("The Example Act",), "count": PAGE, "skip": 2 * PAGE})),
    ("search_by_words", {"words": "notice to quit", "phrase": True, "where": "library", "acts": [], "page": 1},
     ("words", ("notice to quit",), {"phrase": True, "where": "library", "acts": (), "count": PAGE, "skip": 0})),
    ("read_provision", {"act": "The Example Act", "number": "5"}, ("provision", ("The Example Act", "5"), {})),
    ("read_act_contents", {"act": "The Example Act"}, ("contents", ("The Example Act",), {})),
    ("read_judgment", {"label": "J1", "paragraph": "14", "around": 2}, ("judgment", ("J1",), {"paragraph": "14", "around": 2})),
    ("read_judgment", {"label": "J1", "paragraph": None, "around": 0}, ("judgment", ("J1",), {"paragraph": None, "around": 0})),
    ("read_judgment", {"label": "J1", "paragraph": " ", "around": 0}, ("judgment", ("J1",), {"paragraph": None, "around": 0})),
    ("find_judgment", {"citation": "(2019) 5 SCC 1", "name": None},
     ("find_judgment", (), {"citation": "(2019) 5 SCC 1", "name": None})),
    ("find_judgment", {"citation": "", "name": "A v B"}, ("find_judgment", (), {"citation": None, "name": "A v B"})),
    ("read_referred_provisions", {"label": "P3"}, ("referred", ("P3",), {})),
    ("find_citing_judgments", {"label": "J1", "page": 2}, ("citing_judgments", ("J1",), {"count": PAGE, "skip": PAGE})),
])
def test_each_request_is_run_exactly_as_asked_a_page_being_the_librarys_page(name, arguments, expected):
    recording = Recording()
    LibraryTools(recording).read(name, arguments)
    assert recording.asked == [expected]


def test_a_request_the_library_cannot_run_is_told_back_in_words_and_nothing_else_stops():
    refused = LibraryTools(Recording(Refused("A judgment is looked for by its citation or by its name")))
    read = refused.read("find_judgment", {"citation": "(2019) 5 SCC 1", "name": "A v B"})
    assert read.text == words.CANNOT_RUN.format(reason="A judgment is looked for by its citation or by its name")
    assert read.shown == ()
    recording = Recording()
    read = LibraryTools(recording).read("search_by_words", {"words": "x", "phrase": False, "where": "library", "acts": [],
                                                            "page": 0})
    assert read.text == words.CANNOT_RUN.format(reason=words.PAGE_FROM_ONE) and not recording.asked


def test_the_held_law_out_of_reach_and_a_fault_of_the_librarys_own_are_raised_not_told():
    with pytest.raises(LawUnavailable):
        LibraryTools(Recording(LawUnavailable("down", stores=("acts",)))).read("read_provision", {"act": "A", "number": "1"})
    with pytest.raises(ValueError, match="Unknown"):
        LibraryTools(Recording(ValueError("Unknown note: x"))).read("read_provision", {"act": "A", "number": "1"})
    with pytest.raises(ValueError, match="Not one of the library's tools"):
        LibraryTools(Recording()).read("send_search_agents", {})


def test_a_search_page_reads_in_the_approved_words():
    result = Result("words", shown=(
        Shown("P1", "provision", "The Example Tenancy Act, 1999", (piece("106. A monthly tenancy ends on notice."),),
              locator="s.106", mark="not in force according to India Code"),
        Shown("J1", "judgment", "Asha Rao v Vikram Das", (piece("A notice naming the wrong month is no notice.", "12"),),
              court="High Court of Example", year="2004", citation="(2004) 3 EXL 210", found_more=2,
              adverse_treatments=(Treatment("overruled", LATER),))),
        notes=(Note("several_acts", {"act": "Rent Act", "acts": 2}),), more=("judgment",))
    assert render(result) == "\n\n".join([
        words.FROM_ACTS,
        "[P1] The Example Tenancy Act, 1999, s.106\n" + words.MARKED.format(mark="not in force according to India Code")
        + "\n106. A monthly tenancy ends on notice.",
        words.FROM_JUDGMENTS,
        "\n".join([words.JUDGMENT_HEAD.format(label="J1", title="Asha Rao v Vikram Das", court="High Court of Example",
                                              year="2004", citation="(2004) 3 EXL 210"),
                   words.PARAGRAPH.format(place="12"), "A notice naming the wrong month is no notice.",
                   words.FOUND_MORE.format(count=2), words.TREATMENT.format(verb="overruled"),
                   "[J2] Meera Iyer v State of Example, High Court of Example, 2011, (2011) 4 EXL 77",
                   words.PARAGRAPH.format(place="31"), "We are unable to agree with it."]),
        words.MORE.format(kind="judgments", page=2),
        words.NOTE_WORDS["several_acts"].format(act="Rent Act", acts=2)])


def test_a_judgment_found_contents_and_the_judgments_citing_one_read_in_the_approved_words():
    found = Result("find_judgment", shown=(Shown("J3", "judgment", "Ravi Nair v Lata Nair", (), court="Supreme Court of India",
                                                 year="2016", citation="(2016) 9 EXL 1", paragraphs=42),))
    assert render(found).endswith("\n" + words.FOUND_ONLY.format(count=42))
    contents = Result("contents", contents=(Contents("The Example Act, 1999", (("s.1", "Short title"), ("s.2", ""))),))
    assert render(contents) == "\n".join([words.CONTENTS.format(title="The Example Act, 1999"), "s.1: Short title", "s.2"])
    citing = Result("citing_judgments", shown=(Shown("J4", "judgment", "Prakash v Union of Example",
                                                     (piece("As held in Asha Rao.", "8"),), citing=CitingEvidence(
                                                         "2009-03-14", True, (Treatment("followed", LATER),))),),
                    more=("judgment",))
    text = render(citing, page=1, target="J1")
    assert words.DECIDED.format(date="2009-03-14") + "\n" + words.CITES_IT.format(target="J1") in text
    assert words.CITING_TREATMENT.format(target="J1", verb="followed") in text and "[J2] Meera Iyer" in text
    assert not text.startswith(words.FROM_JUDGMENTS) and text.endswith(words.MORE.format(kind="judgments", page=2))


FACTS = {"kind": "provision", "text": "the", "act": "The Example Act", "acts": 2, "number": "5", "readings": ["s.5", "Article 5"],
         "label": "J1", "characters": 40000, "paragraph": "14", "tool": "provision", "count": 3, "citation": "(2019) 5 SCC 1",
         "case": "case-1", "target": "J2", "skip": 0}


@pytest.mark.parametrize("code", NOTES)
def test_every_note_reads_as_its_approved_sentence(code):
    text = note(code, FACTS)
    assert text and "{" not in text and "case-1" not in text


def test_notes_with_two_forms_read_in_the_right_one():
    assert note("nothing_found", {"kind": "judgment"}) == words.NOTE_WORDS["nothing_found"].format(kind="judgments")
    assert note("nothing_found", {"kind": "citing_judgments", "label": "J1", "skip": 0}) == \
        words.NOTE_WORDS["nothing_cites"].format(label="J1")
    assert note("nothing_found", {"kind": "citing_judgments", "label": "J1", "skip": 10}) == \
        words.NOTE_WORDS["nothing_more_cites"].format(label="J1")
    assert note("case_not_held", {"name": "A v B"}) == words.NOTE_WORDS["case_not_held_by_name"].format(name="A v B")
    assert note("cases_unchecked", {"name": "A v B"}) == words.NOTE_WORDS["cases_unchecked"].format(value="A v B")
    assert note("paragraph_in_part", {"label": "J1", "paragraph": "opening of the judgment", "characters": 9}) == \
        words.NOTE_WORDS["paragraph_in_part"].format(label="J1", place="opening of the judgment", characters=9)
    assert note("paragraph_in_part", {"label": "J1", "paragraph": "14", "characters": 9}).startswith("[J1], paragraph 14, ")


def test_what_an_agent_was_shown_under_one_label_gathers_every_piece_in_the_librarys_order_and_survives_saving():
    first = Shown("J1", "judgment", "Asha Rao v Vikram Das", (piece("Twelve.", "12", 12),), court="High Court of Example",
                  found_more=3, citing=CitingEvidence("2009-03-14", True, ()))
    later = Shown("J1", "judgment", "Asha Rao v Vikram Das", (piece("Three.", "3", 3), piece("Twelve.", "12", 12)),
                  court="High Court of Example", paragraphs=40, adverse_treatments=(Treatment("overruled", LATER),))
    seen = merge(merge(None, first), later)
    assert [each.text for each in seen.pieces] == ["Three.", "Twelve."] and seen.found_more == 0 and seen.citing is None
    assert seen.paragraphs == 40 and [each.verb for each in seen.adverse_treatments] == ["overruled"]
    assert from_json(to_json(seen)) == seen
    assert show(seen).split("\n")[1:5] == [words.PARAGRAPH.format(place="3"), "Three.", words.PARAGRAPH.format(place="12"),
                                           "Twelve."]


def test_the_stand_in_librarys_own_results_read_in_held_words_with_a_later_courts_treatment(treated_library):  # noqa: F811
    tools = LibraryTools(treated_library)
    found = tools.read("find_judgment", {"citation": X[4], "name": None})
    (target,) = found.shown
    assert words.FOUND_ONLY.format(count=target.paragraphs) in found.text
    read = tools.read("read_judgment", {"label": target.label, "paragraph": "2", "around": 0})
    assert any(item.label != target.label for item in read.shown), "the later judgment is among what the agent was shown"
    assert words.TREATMENT.format(verb="overruled") in read.text
    for item in read.shown:
        for each in item.pieces:
            assert each.text in read.text


def test_the_stand_in_librarys_provisions_read_with_their_act_and_number(library):  # noqa: F811
    tools = LibraryTools(library)
    read = tools.read("search_by_words", {"words": "seller deliver", "phrase": False, "where": "acts",
                                          "acts": ["Sale of Widgets Act, 2001"], "page": 1})
    assert read.text.startswith(words.FROM_ACTS + "\n\n[P1] ")
    assert all(each.text in read.text for item in read.shown for each in item.pieces)
    missing = tools.read("read_provision", {"act": "The Unheld Act, 1900", "number": "1"})
    assert missing.text == words.NOTE_WORDS["act_not_held"].format(act="The Unheld Act, 1900")
