"""Whether a source writes some words, and what is cited in a text: the one comparison and the one reading that every check of code's now uses (CR-06,
the owner's word of 23 December 2026). Code may be certain of a fault only where these are right."""
import pytest

from nm.shared import labels
from nm.shared.wording import Wording, runs_over

SLIP = "Date of delivery: 13 / 12 / 2026\nThe drawer was UNABLE to pay Rs. 4,85,000/- within fifteen (15) days, at 1.5 per cent.\nThe agree\u00adment \u201cstands\u201d."


@pytest.mark.parametrize("words", [
    "date of delivery", "DATE OF DELIVERY: 13/12/2026", "13/12/2026", "unable\u00a0to  pay", "unable to\npay", "**unable** to pay", "Rs. 485000", "Rs 4,85,000",
    "within fifteen (15) days", "within fifteen 15 days,", "1.5 per cent", "the agreement 'stands'", "The agreement \u201cstands\u201d.",
    "the drawer \u2026 within fifteen", "the drawer ... within fifteen", "[t]he drawer was unable", "the drawer [of the cheque] was unable to pay"])
def test_only_letters_figures_and_their_order_count(words):
    assert Wording(SLIP).writes(words)


@pytest.mark.parametrize("words", [
    "able to pay", "18 / 12 / 2026", "3 / 12 / 2026", "within five (15) days", "within fifteen (5) days", "15 per cent", "5 per cent", "85,000", "Rs. 4,58,000",
    "to pay unable", "the drawer was not unable to pay", "within fifteen \u2026 the drawer", "the agreement was stands", "draw was unable"])
def test_a_changed_word_figure_or_order_is_not_there(words):
    assert not Wording(SLIP).writes(words)


@pytest.mark.parametrize("words", ["", " ", "...", "\u2026", "\u2014", "- / -", "[the notice]"])
def test_words_without_a_letter_or_a_figure_stand_nowhere(words):
    """They would be in every source, and so show nothing (CR-40)."""
    assert not Wording(SLIP).writes(words)


def test_words_of_an_indian_script_are_told_apart_by_their_signs():
    source = Wording("\u0c05\u0c26\u0c4d\u0c26\u0c46 \u0c30\u0c42. 24,000 \u0c1a\u0c46\u0c32\u0c4d\u0c32\u0c3f\u0c02\u0c1a\u0c3e\u0c32\u0c3f")
    assert source.writes("\u0c05\u0c26\u0c4d\u0c26\u0c46 \u0c30\u0c42 24000")
    assert not source.writes("\u0c05\u0c26\u0c4d\u0c26 \u0c30\u0c42 24000") and not source.writes("\u0c1a\u0c46\u0c32\u0c4d\u0c32\u0c3f\u0c02\u0c1a")


FIRST = "7. Either side may end the\ntenancy by giving the other two\nLease deed, page 3 of 9        Initials: ______"
SECOND = "Lease deed, page 4 of 9\nmonths' notice in writing. The deposit\nis returned within thirty days."


@pytest.mark.parametrize("words, over", [
    ("giving the other two months' notice in writing", True), ("Either side may end the tenancy \u2026 notice in writing", True),
    ("by giving the other two [in all] months' notice", True),
    # Code cannot tell a page's foot from lines that are left out without a word, so this too is for a person to see.
    ("Either side may end the months' notice", True),
    # One word is changed, or left out, and what stands on each side of it is written in one of the two pages.
    ("giving the other three months' notice in writing", False), ("giving the other two weeks' notice in writing", False),
    ("giving the other two notice in writing", False), ("by giving the other months' notice in writing", False),
    ("the tenancy is returned within thirty days", False), ("The deposit is returned within sixty days", False), ("notice", False), ("", False)])
def test_a_quotation_can_begin_on_one_page_and_go_on_after_its_foot_and_the_next_ones_head(words, over):
    assert runs_over(Wording(FIRST), Wording(SECOND), words) is over


@pytest.mark.parametrize("words, over", [
    ("the lessor shall allow the appeal", True), ("shall refuse the appeal", False), ("The lessor shall al-low the appeal", True),
    ("shall allow no appeal", False), ("shall allow the appeal with costs", True), ("shall allow the appeal without costs", False)])
def test_the_break_can_part_a_word_and_a_paragraph_begins_after_its_own_number(words, over):
    assert runs_over(Wording("17. The lessor shall al-"), Wording("low the appeal\nwith costs."), words) is over
    assert runs_over(Wording("17. The lessor shall"), Wording("18. allow the appeal\nwith costs."), words.replace("al-low", "allow")) is over


@pytest.mark.parametrize("text, cited, misread, plain", [
    ("As held [J11.36\u2013J11.39].", ["J11.36", "J11.37", "J11.38", "J11.39"], [], "As held."),
    ("As held [J44.62 to 64; P3].", ["J44.62", "J44.63", "J44.64", "P3"], [], "As held."),
    ("As the deed says [D1.2, paragraph 4] here.", ["D1.2"], [], "As the deed says here."),
    ("As held [K. Ramayya, J1.17A].", [], [], "As held [K. Ramayya, J1.17A]."),
    ("As agreed [M3, D9, D1.1].", ["M3", "D1.1"], ["D9"], "As agreed."), ("See [S1.2-S1.4].", ["S1.2", "S1.4"], [], "See."),
    ("From [P9 to P2].", ["P9", "P2"], [], "From."), ("See [sic] and [1].", [], [], "See [sic] and [1].")])
def test_one_pair_of_brackets_names_every_source_of_a_run_and_none_that_is_not_a_label(text, cited, misread, plain):
    found = list(labels.cited_in(text))
    assert [label for one in found for label in one.labels] == cited and [one for each in found for one in each.misread] == misread
    assert labels.left_out(text) == plain
