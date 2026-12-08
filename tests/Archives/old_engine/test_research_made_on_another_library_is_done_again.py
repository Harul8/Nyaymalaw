"""Research made on another version of the held library is done again (plan AN.67, D368, 30 Nov
2026). Saved research is reused three ways - a follow-up keeps each dispute's research it adds
nothing to (D175), an answer resumed at a stop keeps what it finished (D70), and research of what
is new gives back a dispute's earlier searches (48i) - and the writing reads each provision a
section cites back from the library as served, withholding the whole answer where it differs. So
research is reused only where each of its searches was made on the library now served, and
research not kept is no longer saved as researched. Offline: scripted models and search; the
words are invented."""
from nm.core_engine import turn
from tests.guided import intake
from tests.test_a_follow_up_starts_from_the_last_understanding import (
    answered_first,
    card,
    followed,
    reader_says,
)
from tests.test_a_follow_up_starts_from_the_last_understanding import (
    go as go_on,
)
from tests.test_a_follow_up_starts_from_the_last_understanding import (
    held as held_now,
)
from tests.test_a_message_while_a_matter_waits import CHAT, SENT, Reader, judged, reading, say
from tests.test_additions_are_the_advocates_messages import go
from tests.test_core_answer_sections import Scripted, scripted_answers
from tests.test_research_only_what_is_new import NEW, WORDS, phrased, searched


def _part(searched_on, further_on=None):
    part = {"plan": {"work": [{"id": "w1"}, {"id": "w2"}]},
            "searches": {"w1": {"corpus_revisions": searched_on, "candidates": []}}}
    if further_on is not None:
        part["further"] = {"D1": {"searches": {"w2": {"corpus_revisions": further_on,
                                                      "candidates": []}}}}
    return part


def test_research_is_made_on_the_library_served_only_where_every_search_of_it_was():
    held = {"provision": "acts-1", "judgment": "cases-1"}
    assert turn._made_on(_part(held), held)
    assert not turn._made_on(_part({**held, "provision": "acts-0"}), held)
    assert not turn._made_on(_part({**held, "judgment": "cases-0"}), held)
    further = {**held, "provision": "acts-0"}
    assert not turn._made_on(_part(held, further), held), "a further search too"
    assert turn._made_on(_part(held, held), held)
    # A version that cannot be told now is not compared; a searcher that tells none, nothing is.
    assert turn._made_on(_part({**held, "provision": "acts-0"}), {**held, "provision": None})
    assert turn._made_on(_part({**held, "provision": "acts-0"}), {})


def _library_changed(served, monkeypatch):
    acts = served.app.legal_search.collections["provision"]
    monkeypatch.setattr(acts, "revision", lambda: "another-corpus")


def _gos(served):
    stopped = served.client.get(f"/api/chats/{CHAT}").json()["pending"]["stopped"]
    return [offered["said"] for offered in stopped["waiting"]["gos"]]


def _all_made_on_the_library_served(served):
    now = turn._served(served.app.legal_search)
    return all(turn._made_on(part, now) for part in held_now(served)["steps"]["parts"].values())


def test_a_follow_up_after_the_library_changed_researches_every_dispute_again(served, monkeypatch):
    answered_first(served)
    reader_says(served, {"kind": "same_matter", "new_questions": [],
                         "said": "Taken as a request to say it more simply."})
    _library_changed(served, monkeypatch)
    assert followed(served).json()["detail"]["code"] == "waiting"
    record = held_now(served)
    assert record["go"]["taken"]["route"] == "kept", "the understanding is still kept"
    assert record["steps"]["parts"] == {}, "no research made on the library before is kept"
    assert "The law found before" not in card(served)["taken"]
    searches = searched(monkeypatch)
    assert go_on(served, "end_to_end").status_code == 200
    assert searches, "each dispute is searched again, on the library now served"


def test_a_write_after_the_library_changed_writes_nothing_on_research_made_before(
        served, monkeypatch):
    scripted = Scripted()
    scripted_answers(served, scripted)
    assert served.client.post("/api/turn", json=SENT).json()["detail"]["code"] == "waiting"
    intake(served.client, CHAT)
    assert go(served, "research").json()["detail"]["code"] == "waiting"
    assert set(held_now(served)["steps"]["parts"]) == {"D1", "D2"}
    _library_changed(served, monkeypatch)
    searches = searched(monkeypatch)
    assert go(served, "write").json()["detail"]["code"] == "waiting"
    steps = held_now(served)["steps"]
    assert steps["parts"] == {}, "research made on the library before is no longer saved"
    assert not (steps.get("answered") or {}).get("sections"), "nothing is written on it"
    assert searches == [], "a step that may not research searches nothing"
    assert {"Research: Dispute 1", "Research: Dispute 2"} <= set(_gos(served)), \
        "the stop offers to research it again"


def test_what_is_new_is_not_searched_on_the_earlier_searches_of_another_library(
        served, monkeypatch):
    scripted = Scripted()
    scripted_answers(served, scripted)
    phrased(served)
    assert served.client.post("/api/turn", json=SENT).json()["detail"]["code"] == "waiting"
    intake(served.client, CHAT)
    assert go(served, "research").json()["detail"]["code"] == "waiting"
    assert go(served, "write", ["D1"]).json()["detail"]["code"] == "waiting"
    work = held_now(served)["steps"]["understood"]["plan"]["work"]
    earlier = [item["id"] for item in work if item["dispute"]["id"] == "D1"]
    reading(served, Reader(judged(kind="information", disputes=["D1"], new_questions=[NEW],
                                  said="Taken as new information.")))
    assert say(served, WORDS).json()["detail"]["code"] == "heard"
    _library_changed(served, monkeypatch)
    asked = searched(monkeypatch)
    assert go(served, "research", ["D1"]).json()["detail"]["code"] == "waiting"
    assert all(any(query.startswith(identity + ":q") for query in asked) for identity in earlier), \
        "the dispute's earlier questions are searched again, not given back"
    assert _all_made_on_the_library_served(served)
