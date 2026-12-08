"""Moved from tests/test_an_advocate_writes_the_particulars_of_their_conversation.py (plan R1.3, D481-D482, 8 Dec 2026): NM's proposed particulars were read from the old engine's saved understanding, which D481 no longer reads; R1.3 answers no proposals.

Archived by retired responsibility; not collected (tests/conftest.py collect_ignore). The kept tests stay in the file
they came from."""
from __future__ import annotations
import pytest
from nm.app import api
from tests.served_application import OTHER, successful


def answer(parties):
    return {"activities": {"research": {"plan": {"proposal": {"understanding": {"parties": parties}}}}}}


PARTIES = [
    {"who": "Greenfield Builders", "role": "builder", "parts": [{"proceeding": "Consumer complaint no. 41 of 2025"}]},
    {"who": "Asha  Rao", "role": "buyer", "client": True,
     "parts": [{"proceeding": "Consumer complaint no. 41 of 2025"}, {"proceeding": "the notice before suit"}]},
    {"who": "See https://example.test", "role": "a party whose words carry a link"},
]


def test_nm_proposes_the_client_first_then_the_other_parties_and_each_proceeding_named_with_a_number():
    proposed = api._proposed_particulars([answer([{"who": "An earlier party"}]), {"activities": {}}, answer(PARTIES),
                                          {"activities": {"research": {"plan": {"proposal": {"understanding": {
                                              "parties": []}}}}}}], {})
    assert proposed == {
        "client": [{"value": "Asha Rao", "said": "NM took this party as your client"},
                   {"value": "Greenfield Builders", "said": "A party in NM's understanding of the matter"}],
        "case_number": [{"value": "Consumer complaint no. 41 of 2025", "said": "A proceeding the papers name"}]}, (
        "the last understanding that names parties; a later answer naming none is passed over; a party whose words carry a "
        "link is never offered; a proceeding without a number is not a case number")
    kept = {"client": "Asha Rao", "case_number": "Consumer complaint no. 41 of 2025"}
    assert api._proposed_particulars([answer(PARTIES)], kept) == {
        "client": [{"value": "Greenfield Builders", "said": "A party in NM's understanding of the matter"}],
        "case_number": []}, "what is already kept is not proposed again"
    assert api._proposed_particulars([], {}) == {"client": [], "case_number": []}
