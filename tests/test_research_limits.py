"""What the advocate is told NM could not look up: what it did not get in the end, and never a try that it put right."""
import json

import pytest

from nm.engine.inquiry import Inquiry, recorded, recovered
from nm.engine.tools import Answer
from standins.gateway import asks, hand_in, in_order
from tests.engine.test_lead import SEARCH as FIND, Turn

READ, SEARCH = "read_exactly", "search_the_library"
FORM = Answer("This could not be done. label: it does not say which one source to read.", status="refused", gaps=("it does not say which one source to read",))


def had(*labels, of=()):
    return Answer("The words.", tuple(labels), True, "complete", passages=tuple(of))


def none_by_that_name(*near):
    return Answer("The library holds no judgment, or more than one, between parties named exactly so.\n\n"
                  f"What comes near it: {'; '.join(near)}.\n\nLibrary edition one.", status="missing", near=near)


def told(*tried):
    inquiry = Inquiry()
    for tool, given, answer in tried:
        inquiry.remember(tool, json.dumps(given), 1, answer)
    assert set(inquiry.limits(told=True)) <= set(inquiry.limits())  # The reader is given these, and what NM was offered and left unread.
    return inquiry.limits(told=True)


@pytest.mark.parametrize("tried", [
    # The passage it named was read: under its label, or with the paragraphs around it.
    [(READ, {"label": "J4.17", "judgment": "A v. B"}, FORM), (READ, {"label": "J4.17"}, had("J4.17"))],
    [(READ, {"label": "J4.17", "judgment": "A v. B"}, FORM), (READ, {"judgment": "A v. B", "paragraph": "16", "around": 2}, had("J4.15", "J4.16", "J4.17"))],
    [(READ, {"label": "J4.17"}, had("J4.17")), (READ, {"label": "J4.17", "act": "The Contract Act"}, FORM)],
    # It named two sources, and either was then read alone. A model fills the names it does not use with nothing.
    [(READ, {"label": "P5", "act": "The Contract Act, 1872", "provision": "section 7", "judgment": None}, FORM),
     (READ, {"label": None, "act": "The Contract Act, 1872", "provision": "section 7", "judgment": None}, had("P9"))],
    [(READ, {"label": "J2.4", "judgment": "A v. B"}, FORM), (READ, {"judgment": "A v. B"}, had("J2.1"))],
    # It was asked for again by a name the library offered.
    [(READ, {"judgment": "A v B"}, none_by_that_name("A & Ors vs B & Anr (High Court, 1973)")), (READ, {"judgment": "A & Ors vs B & Anr"}, had("J1.1"))],
    [(READ, {"act": "Contract Act", "provision": "section 7A"}, none_by_that_name("The Contract Act, 1872")),
     (READ, {"act": "The Contract Act, 1872", "provision": "section 7A"}, had("P2"))],
    # Its source was then read under a label: the one it named, or one the library offered for that name.
    [(READ, {"judgment": "A v. B", "paragraph": "10"}, none_by_that_name("M/S. A vs B & Anr, 1973 REPORT 5 (High Court, 1973)")),
     (READ, {"label": "J7.8"}, had("J7.8", of=["M/S. A vs B & Anr, 1973 REPORT 5 (High Court, 1973), paragraph 8"]))],
    [(READ, {"label": "J2.4", "judgment": "A v. B"}, FORM), (READ, {"label": "J2.1"}, had("J2.1", of=["A v. B (High Court, 1973), paragraph 1"]))],
    [(READ, {"act": "Contract Act", "provision": "section 7A"}, none_by_that_name("The Contract Act, 1872")),
     (READ, {"label": "P2"}, had("P2", of=["The Contract Act, 1872, section 7A"]))],
    [(READ, {"act": "The Contract Act, 1872", "provision": "section 7B"}, none_by_that_name("section 7", "section 7A")),
     (READ, {"label": "P2"}, had("P2", of=["The Contract Act, 1872, section 7A"]))],
    # The library offered what it holds by such a name, and NM left it unread. It is not without it.
    [(READ, {"judgment": "A v B", "paragraph": "39"}, none_by_that_name("A & Ors vs B & Anr, 1973 REPORT 5 (High Court, 1973)"))],
    [(READ, {"judgment": "State v B"}, none_by_that_name("State vs B (High Court, 1973)", "State vs B & Ors (High Court, 1981)"))],
    [(READ, {"act": "Contract Act", "provision": "section 7A"}, none_by_that_name("The Contract Act, 1872"))],
    [(SEARCH, {"looking_for": "an offer", "act": "Contract Act"}, Answer("No Act of exactly this title. Search with one of these: The Contract Act, 1872.", status="refused")),
     (SEARCH, {"looking_for": "an offer", "act": "The Contract Act, 1872"}, had("P2"))],
    # The same of a search, whatever words the next one then used (real run of 24 December 2026).
    [(SEARCH, {"looking_for": "an offer", "act": "Contract Act"}, Answer("No Act of exactly this title.", status="refused", near=("The Contract Act, 1872",))),
     (SEARCH, {"looking_for": "a proposal by letter", "act": "The Contract Act, 1872"}, had("P2"))],
    # NM read on in a judgment past where its labels end: a slip of its own, and no gap in the library (real run of 24 December 2026).
    [(READ, {"label": "J171.passage.8"}, had("J171.passage.8")), (READ, {"label": "J171.passage.12"}, Answer("Never given out.", status="refused"))],
])
def test_a_try_that_was_put_right_is_no_limit_of_the_research(tried):
    assert told(*tried) == []


@pytest.mark.parametrize("tried", [
    [(READ, {"label": "J9.1"}, FORM)],
    [(READ, {"label": "J9.1"}, FORM), (READ, {"label": "J4.17"}, had("J4.17"))],
    [(READ, {"label": "P5", "act": "The Contract Act, 1872", "provision": "section 7"}, FORM),
     (READ, {"act": "The Contract Act, 1872", "provision": "section 8"}, had("P9"))],
    [(READ, {"act": "The Contract Act, 1872", "provision": "section 107A"}, none_by_that_name("section 106", "section 107")),
     (READ, {"act": "The Contract Act, 1872", "provision": "section 10"}, had("P2"))],
    # The library holds nothing by such a name, whatever else was then read.
    [(READ, {"judgment": "A v. B"}, none_by_that_name())],
    [(READ, {"judgment": "A v. B"}, none_by_that_name()), (READ, {"label": "J3.1"}, had("J3.1", of=["C vs D (High Court, 1973), paragraph 1"]))],
    # It holds the Act, and no such provision in it: the others that it offered are not the one asked for.
    [(READ, {"act": "The Contract Act, 1872", "provision": "section 107A"}, none_by_that_name("section 106", "section 107"))],
    [(READ, {"act": "The Contract Act, 1872", "provision": "section 7B"}, none_by_that_name("section 7", "section 7A")),
     (READ, {"label": "P3"}, had("P3", of=["The Contract Act, 1872, section 70"]))],
    # The search was made again without the Act it was for, so what that Act says was still not looked up.
    [(SEARCH, {"looking_for": "rent", "act": "Rent Control Act"}, Answer("No Act of exactly this title.", status="refused")),
     (SEARCH, {"looking_for": "rent"}, had("P2"))],
    # A search that left a part of the library out did so, whatever else was then asked.
    [(SEARCH, {"looking_for": "rent", "states": ["Telangana"]}, Answer("Some.", ("P1",), False, "partial", gaps=("local rules not held",))),
     (SEARCH, {"looking_for": "rent"}, had("P2"))],
])
def test_what_nm_did_not_get_in_the_end_is_told(tried):
    assert len(told(*tried)) == 1


@pytest.mark.parametrize("asked, held", [
    ("Ramayya v. Sri Mohanan", "Ramayya vs Sri Mohana"), ("Godavari Mills Limited v. Sundar Credits Private Limited", "Godavari Mills Limited vs Sundar Credits Private ..."),
    ("Krishna Estates Pvt. Ltd. v. East Coast Electricity Co. Ltd.", "Krishna Estates Pvt. Ltd. vs East Coast Eletrictiy ..."), ("Ramayya", "Ramayya vs Sri Mohana"),
    ("Shyamlal v. V. Jagannadha Rao", "Shyamlal vs V. Jagannadh Ra"), ("Ramayya v Secretary, Ports Department", "Ramayya vs The Secretary, Ports And ...")])
def test_the_advocate_is_not_told_that_the_library_lacks_a_judgment_that_it_gave(asked, held):
    """Real runs of 24 December 2026: the library's names can be cut short or misspelt. Asked for by its right name it gives nothing, though a search
    gave the judgment, and the reply then said that the library has none of that name. The independent reader held sound advice for that note alone."""
    by_name = READ, {"judgment": asked, "paragraph": "9"}, none_by_that_name()
    found = SEARCH, {"looking_for": "rent"}, had("J2.4", of=[f"{held}, 1973 REPORT 5 (High Court, 1973), paragraph 4"])
    another = SEARCH, {"looking_for": "rent"}, had("J2.4", of=["Ramayya vs Venkat Rao, 1973 REPORT 5 (High Court, 1973), paragraph 4", "The Contract Act, 1872, section 7"])
    assert told(found, by_name) == told(by_name, found) == []
    assert len(told(by_name)) == 1 and (asked == "Ramayya" or len(told(another, by_name)) == 1)
    inquiry = Inquiry()
    for tool, given, answer in (found, by_name):
        inquiry.remember(tool, json.dumps(given), 1, answer)
    assert len(inquiry.limits()) == 1, "code cannot be certain that it is the same one, so the reader is told"


def test_the_reply_does_not_contradict_what_the_lead_went_on_to_read():
    wrongly_put, rightly = (READ, {"label": "J1.17", "judgment": "Nobody v. Nothing"}), (READ, {"label": "J1.17"})
    turn = Turn(in_order(asks(FIND), asks(wrongly_put), asks(rightly), hand_in("An email will do [J1.17].")))
    assert turn.run()["saved"] == "yes" and turn.reply() == "An email will do [J1.17]."
    left = Turn(in_order(asks(FIND), asks(wrongly_put), hand_in("The Act asks for writing [P1].")))
    assert left.run()["saved"] == "yes" and "**Research limits**" in left.reply() and "Nobody v. Nothing" in left.reply()


def test_what_was_read_is_known_again_after_a_break_and_an_older_receipt_still_opens():
    answer = had("J7.8", of=["A vs B (High Court, 1973), paragraph 8"])
    given = json.dumps({"label": "J7.8"})
    kept = recorded(READ, given, 1, answer)
    assert recovered(kept, READ, given, 1) == answer
    older = json.loads(kept)
    del older["answer"]["passages"], older["answer"]["near"]
    assert recovered(json.dumps(older), READ, given, 1) == had("J7.8")
