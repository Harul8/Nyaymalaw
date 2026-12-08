"""Figures a page prints in square brackets are compared like any other (plan D483, R1.3).

The figure comparison used to read a page through a helper that took out every square-bracketed span as the reader's note. A page
can print square brackets itself, so two copies reading 25,000 and 26,000 were flagged, and the same two figures in brackets were
not. Only the notes the page reader can identify as its own are set aside now - a mark alone ([signature], [illegible]) and the
label of a note that transcribes ([stamp: ...], [Handwritten: ...]), whose words are the page's - and every other bracketed text
is kept, since its origin is uncertain. The papers here are synthetic.
"""
from nm.core_engine import page_reading
from nm.core_engine.copy_figures import differences

FILLER = " ".join(f"term{n}" for n in range(60))


def passage(amount, *, before="", after=""):
    return (f"Receipt issued at the branch office {before} the buyer paid the seller the sum of {amount} towards the price of the "
            f"plot in the layout {FILLER} witnessed at the office of the registrar {after}")


def page(document, text):
    return {"document": document, "key": document, "page": 1, "text": text}


def figures(found):
    return [(figure["first"], figure["second"]) for finding in found for figure in finding["figures"]]


def test_two_copies_reading_an_amount_differently_are_flagged_whether_or_not_it_is_in_square_brackets():
    plain = differences([page("receipt.pdf", passage("Rs.25,000")), page("scan.pdf", passage("Rs.26,000"))])
    bracketed = differences([page("receipt.pdf", passage("[Rs.25,000]")), page("scan.pdf", passage("[Rs.26,000]"))])
    assert figures(plain) == [("rs.25", "rs.26")]
    assert figures(bracketed) == figures(plain)


def test_copies_that_differ_only_by_the_readers_own_marks_are_not_flagged():
    one = passage("Rs.25,000", after="[signature] [stamp]")
    other = passage("Rs.25,000", before="[illegible]", after="[seal]")
    assert differences([page("receipt.pdf", one), page("scan.pdf", other)]) == []


def test_what_a_labelled_note_transcribes_is_the_pages_and_is_compared():
    one = passage("Rs.25,000", after="[stamp: Received 12.03.2024]")
    other = passage("Rs.25,000", after="[stamp: Received 13.03.2024]")
    assert figures(differences([page("receipt.pdf", one), page("scan.pdf", other)])) == [("12.03.2024", "13.03.2024")]


def test_the_page_reader_sets_aside_only_its_own_notes():
    text = "Paid [Rs.25,000] [signature] [stamp: Registrar, City Civil Court] [Handwritten: 812] [illegible] [sic] [see page 4]"
    assert page_reading.page_words(text).split() == ["Paid", "[Rs.25,000]", "Registrar,", "City", "Civil", "Court", "812",
                                                     "[sic]", "[see", "page", "4]"]
