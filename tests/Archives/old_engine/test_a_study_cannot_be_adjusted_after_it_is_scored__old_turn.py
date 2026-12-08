"""Moved from tests/test_a_study_cannot_be_adjusted_after_it_is_scored.py (plan R1.3, D481-D482, 8 Dec 2026): its positive control reads MUST_BE_SAYABLE from the comprehension journey of the old engine's answer, archived with it (plan R1.3).

Archived by retired responsibility; not collected (tests/conftest.py collect_ignore). The kept tests stay in the file
they came from."""
from __future__ import annotations
import pytest


def test_a_screen_saying_none_of_these_is_caught():
    """A POSITIVE CONTROL ON `MUST_BE_SAYABLE`, which lives in the browser
    suite and is therefore not exercised by Class-A.

    The list was written twice. The first version came from the criterion's
    own vocabulary, reported two categories missing that were on the screen in
    the product's better words, and would have been "fixed" by widening it
    until it passed -- which is how a check stops being able to fail. This is
    what stops the second version going the same way: a page saying none of
    these must still be reported as saying none of them.
    """
    from tests.test_the_journey_of_comprehension import MUST_BE_SAYABLE

    empty = "an entirely blank page with no words on it at all"
    missing = [name for name, phrases in MUST_BE_SAYABLE
               if not any(p in empty for p in phrases)]
    assert len(missing) == len(MUST_BE_SAYABLE), missing

    # AND EVERY CATEGORY IS SATISFIABLE. A phrase nothing could ever match
    # would make its category permanently missing, which reads as a product
    # defect and is a typing error.
    for name, phrases in MUST_BE_SAYABLE:
        assert phrases, name
        for phrase in phrases:
            assert phrase == phrase.lower(), (name, phrase)
