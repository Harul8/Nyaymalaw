"""Cards, checked on both sides (docs/03_design/shared.md, sections 6 and 7)."""
import pytest

from nm.shared import identifiers
from nm.shared.cards import (Card, Task, fingerprint, group, identifier, label, many, one_of, optional, required, whole_number,
                             words, yes_or_no)
from nm.shared.failures import Failure

TURN = identifiers.new("turn")
PRIVATE = "the sale deed of Plot 14, Kondapur"


def a_card(version=1):
    return Card("H99", "An example", "The example part", "A test", "Show how a card is checked.", {
        "answer": Task("Answers a question.", takes={
            "turn": required(identifier("turn"), "the turn"),
            "about": required(label("X"), "the dispute it is about", "X2"),
            "question": required(words(), "the question, in the advocate's own words"),
            "how": optional(one_of("short", "full"), "how full the answer is"),
            "sources": optional(many(group(label=required(label("D", "J"), "where"), page=optional(whole_number(1), "page"))), "what it rests on"),
        }, gives={"done": required(yes_or_no(), "whether it was answered"), "words": optional(words(), "the answer")})},
        failures=("store.busy",), side_effects="None", bound=1, version=version)


def asked(card=None, answer=None, **changes):
    card = card or a_card()
    provided = card.provides("answer", lambda **_: {"done": True, "words": "Yes."} if answer is None else answer)
    values = {"turn": TURN, "about": "X2", "question": PRIVATE} | changes
    return card.uses("answer", provided)(**{name: value for name, value in values.items() if value != "left out"})


def refused(**changes) -> Failure:
    with pytest.raises(Failure) as caught:
        asked(**changes)
    assert caught.value.code == "handover.refused" and caught.value.handover.startswith("H99 answer")
    return caught.value


def test_what_fits_passes():
    assert asked(how="full", sources=[{"label": "D3.12", "page": 1}]) == {"done": True, "words": "Yes."}


@pytest.mark.parametrize("changes, field, says", [
    ({"turn": "left out"}, "turn", "missing"),
    ({"turn": identifiers.new("matter")}, "turn", "identifier of a turn"),
    ({"about": PRIVATE}, "about", "a dispute"),
    ({"about": "D3.12"}, "about", "a dispute"),
    ({"how": "in full"}, "how", "one of: short, full"),
    ({"question": 7}, "question", "text"),
    ({"colour": "blue"}, "an unrecognised field", "no such field"),
    ({"sources": [{"label": "D3.12"}, {"label": "X2"}]}, "sources", "in item 2, in label"),
    ({"sources": [{"label": "D3.12", "page": True}]}, "sources", "in page"),
    ({"sources": "D3.12"}, "sources", "not a list"),
])
def test_what_does_not_fit_is_refused_with_its_field_and_how_to_put_it_right(changes, field, says):
    failure = refused(**changes)
    assert failure.field == field and says in failure.problem + " " + failure.remedy and failure.remedy


def test_a_refusal_never_repeats_the_words_that_did_not_fit():
    for changes in ({"about": PRIVATE}, {"turn": PRIVATE}, {"how": PRIVATE}, {"sources": [PRIVATE]}, {PRIVATE: 1}):
        failure = refused(**changes)
        assert "Plot" not in str(failure) and "Plot" not in repr(vars(failure))


def test_the_free_field_is_never_checked_for_its_form():
    for text in ("", "#### x", "[D3", "అ अ ا", "{" * 5000):
        assert asked(question=text)["done"]


def test_what_comes_back_is_checked_too():
    assert refused(answer={"done": "yes"}).field == "done"
    assert refused(answer={}).field == "done"
    assert refused(answer=PRIVATE).field is None


def test_the_two_sides_must_hold_the_same_version():
    provided = a_card(version=1).provides("answer", lambda **_: {"done": True})
    with pytest.raises(Failure) as caught:
        a_card(version=2).uses("answer", provided)
    assert caught.value.code == "handover.refused"
    with pytest.raises(Failure):
        a_card().uses("answer", lambda **_: {"done": True})


def test_a_failure_inside_the_provider_passes_through_as_it_is():
    def busy(**_):
        raise Failure("store.busy")
    card = a_card()
    with pytest.raises(Failure) as caught:
        card.uses("answer", card.provides("answer", busy))(turn=TURN, about="X1", question="?")
    assert caught.value.code == "store.busy" and card.names(caught.value) and not card.names(Failure("store.key_missing"))


def test_a_card_cannot_name_a_code_outside_the_list():
    with pytest.raises(ValueError):
        Card("H99", "", "", "", "", {}, ("store.sleepy",), "None", 1)


def test_kinds_are_exact():
    assert fingerprint().problem("a" * 64) is None and fingerprint().problem("A" * 64) and fingerprint().problem("a" * 63)
    assert whole_number(1, 3).problem(3) is None and whole_number(1, 3).problem(4) and whole_number().problem(1.0)
    with pytest.raises(ValueError):
        identifier("plot")
