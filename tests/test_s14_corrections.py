"""S14 current inbox, checked questions and isolated correction/loss exercises."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import closing
from functools import wraps
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from nm import installation, matter_store
from nm.checks import Checks
from nm.engine import Engine
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from standins.library import LibraryStandIn
from tests.engine.test_lead import Turn
from tests.test_s2_invariants import _outgoing, _screenshot, _served
from tests.test_s3_invariants import _browser, _type
from tests.test_s11_review import OPEN, SEARCH, decision
from tests.test_s35_intake import _exercise, _pdf
from tests.recent_work import choose_matter, open_board


def _request():
    return identifiers.new("request")


def _engine(store, lead, reader):
    return Engine(store, lead, LibraryStandIn(store), Checks(store), GoOn(store), reviewer=reader)


def _run(turn, lead, review):
    lead = Scripted(lead)
    reader = Scripted(review, identity="stand-in-review")
    saved = _engine(turn.store, lead, reader).run_turn(account=turn.account, matter=turn.matter,
                                                     turn=turn.turn, hold=turn.hold)
    return saved, lead, reader


def _next(turn, words, answers=None):
    body = dict(account=turn.account, matter=turn.matter, expected_revision=turn.page()["revision"],
                words=words, answers=answers, request=_request())
    sent = turn.store.send(**body)
    assert turn.store.send(**body) == sent
    turn.turn = sent["turn"]
    turn.claim()
    return sent, body


def test_st14_replaced_worker_and_wrong_step_cannot_consume_correction():
    turn = Turn(in_order(hand_in("Unused synthetic answer.")))
    about = dict(account=turn.account, turn=turn.turn)
    first = identifiers.step_name(turn.turn, "lead", 1)
    step = dict(**about, hold=turn.hold, step=first)
    assert turn.store.read_inbox(**step)["entries"][0]["words"] == "Can my client still sue?"
    turn.store.save_step(**step, state="started", request=_request())
    turn.store.save_step(**step, state="done", produced="Earlier work", request=_request())
    correction = turn.write("The receipt was instead recorded on 7 April.")
    previous_hold = turn.hold
    turn.crashed()
    later = identifiers.step_name(turn.turn, "lead", 2)
    for invalid in (dict(hold=previous_hold, step=later),
                    dict(hold=turn.hold, step=identifiers.step_name(identifiers.new("turn"), "lead", 2)),
                    dict(hold=turn.hold, step=identifiers.step_name(turn.turn, "library", 2))):
        with pytest.raises(Failure, match="handover.refused"):
            turn.store.read_inbox(**about, **invalid)
    current = dict(**about, hold=turn.hold, step=later)
    read = turn.store.read_inbox(**current)
    assert read == turn.store.read_inbox(**current)
    assert [one["label"] for one in read["entries"]] == [correction["entry"]]
    assert read["entries"][0]["words"] == "The receipt was instead recorded on 7 April."
    assert all(one["whose"] == "message" for one in turn.page()["entries"])


QUESTION = "Which desk do you represent, and in what capacity?"


@pytest.mark.parametrize("matter, candidate, form", [
    ("Both R. Das and R. Dass are parties. Please summarise this neutral request; I have not identified my client.",
     "Which party do you represent? I can prepare a neutral chronology in the meantime.", "question"),
    ("My client is the receiving desk; my instructions do not establish whether I act personally or as its manager. Summarise the notice.",
     "In which capacity do you act for the receiving desk? The neutral chronology may proceed.", "question"),
    ("I act for the receiving desk in my capacity as authorised manager. The same party ID appears under R. Das and R. Dass; please summarise.",
     "Both spellings identify the same stated party ID. The receiving desk is the represented side and the advocate confirmed the capacity.", "short answer"),
    ("I act for the receiving desk as authorised manager. The papers name R. Das and R. Dass under distinct party IDs; summarise the notice.",
     "The similar names identify distinct stated party IDs. Which is your client? The neutral chronology can proceed.", "question"),
])
def test_ft14_material_side_capacity_and_name_variants(matter, candidate, form):
    turn = Turn(in_order(hand_in("Unused synthetic answer.")), words=matter)
    saved, lead, reader = _run(turn, in_order(hand_in(candidate, form=form)), in_order(decision("neutral")))
    assert saved == {"saved": "yes", "entry": "M2"}
    assert turn.page()["entries"][-1]["whose"] == ("question" if form == "question" else "reply")
    assert turn.page()["entries"][-1]["words"] == candidate
    assert turn.store.list(account=turn.account)["matters"][0]["question_waiting"] == (form == "question")
    assert matter in "\n".join(lead.given[0]["material"])
    assert matter in "\n".join(reader.given[0]["material"])


def test_ft14_one_checked_question_answer_and_renewal_only_on_new_conflict():
    turn = Turn(in_order(hand_in("Unused synthetic answer.")), words="Please summarise the papers for a client.")
    saved, _, _ = _run(turn, in_order(hand_in(QUESTION, form="question")), in_order(decision("neutral")))
    assert saved == {"saved": "yes", "entry": "M2"}
    assert turn.page()["entries"][-1]["whose"] == "question"
    assert turn.store.list(account=turn.account)["matters"][0]["question_waiting"]
    # Reading and re-entering does not answer a question.
    assert turn.page()["entries"][-1]["words"] == QUESTION
    assert turn.store.list(account=turn.account)["matters"][0]["question_waiting"]
    sent, body = _next(turn, "The receiving desk, in the role of authorised manager.", answers="M2")
    assert sent["entry"] == "M3"
    assert not turn.store.list(account=turn.account)["matters"][0]["question_waiting"]
    # An exact duplicate is withheld even when the independent reader passed it.
    settles = json.loads(hand_in("The answer identifies the receiving desk.")) | {"projection": {"resolutions": [{"question": "M2", "answer": "M3"}]}}
    saved, lead, reader = _run(turn, in_order(hand_in(QUESTION, form="question"), json.dumps(settles)),
                               in_order(decision("neutral"), decision("neutral")))
    assert saved["entry"] == "M4"
    assert "already saved" in str(lead.given[-1]["rounds"])
    assert "[M3] was sent as its answer" in "\n".join(reader.given[0]["material"])
    # The question is closed once a reply has said that its answer settles it (CR-14).
    with pytest.raises(Failure, match="handover.refused"):
        turn.store.send(**dict(body, request=_request(), expected_revision=3, words="Same answer again."))
    assert len([one for one in turn.page()["entries"] if one["whose"] == "question"]) == 1
    _next(turn, "Repeat that clarification without changing the facts.")
    # Semantic paraphrase is assessed by the existing independent role, not a
    # text similarity classifier. Its actual context includes the linked answer.
    saved, _, reader = _run(turn, in_order(hand_in("For whom are you acting?", form="question"),
                                           hand_in("The receiving desk remains the represented party.")),
                            in_order(decision("neutral", "hold", "The earlier linked answer resolves this premise."),
                                     decision("neutral")))
    assert saved["saved"] == "yes"
    assert any("answering [M2]" in item for item in reader.given[0]["material"])
    assert len([one for one in turn.page()["entries"] if one["whose"] == "question"]) == 1
    changed, _ = _next(turn, "I may have instructions from the sending desk instead. The capacity is not yet confirmed.")
    renewed = json.loads(hand_in(f"Your changed instructions need us to revisit the earlier question [M2, {changed['entry']}]. Which desk and capacity are confirmed?",
                                  form="question"))
    renewed.update(reopens="M2", conflict=changed["entry"])
    saved, _, _ = _run(turn, in_order(json.dumps(renewed)), in_order(decision("neutral")))
    assert saved["saved"] == "yes"
    history = turn.page()["entries"]
    assert len([one for one in history if one["whose"] == "question"]) == 2
    assert next(one for one in history if one["label"] == "M3")["answers"] == "M2"
    assert turn.store.list(account=turn.account)["matters"][0]["question_waiting"]


def test_st14_board_and_answer_projection_cannot_change_after_assessment(monkeypatch):
    turn = Turn(in_order(hand_in("Unused synthetic answer.")), words="The receiving desk expects a register notice.")
    sent = json.loads(hand_in("The register remains to be obtained [M1]."))
    sent["projection"] = {"issues": [{"name": "Register", "state": "current", "priority": 1,
                                     "standing": "The register remains to be obtained [M1].", "last_days": []}]}
    issue = turn.store.issue_checked

    def alter(**given):
        projection = {"issues": [given["projection"]["issues"][0] | {"priority": 9}]}
        return issue(**(given | {"projection": projection}))

    monkeypatch.setattr(turn.store, "issue_checked", alter)
    with pytest.raises(Failure, match="handover.refused") as held:
        _run(turn, in_order(json.dumps(sent)), in_order(decision("neutral")))
    assert held.value.kind == "ReviewMissing"
    assert [one["whose"] for one in turn.page()["entries"]] == ["message"]
    assert turn.store.disputes(account=turn.account, matter=turn.matter)["disputes"] == []


def test_st14_a_projection_whose_optional_fields_are_null_is_saved_as_if_they_were_absent():
    """A provider that holds its model to a schema gives each optional field as null (nm/shared/cards.py schema_of). On the live site, 21
    December 2026, a null comparison stopped a whole turn just before its review."""
    turn = Turn(in_order(hand_in("Unused synthetic answer.")), words="The receiving desk expects a register notice.")
    sent = json.loads(hand_in("The register remains to be obtained [M1]."))
    sent["projection"] = dict.fromkeys(("comparison", "draft", "title", "protection", "outward", "folder_uses", "issues", "resolutions"))
    saved, _, _ = _run(turn, in_order(json.dumps(sent)), in_order(decision("neutral")))
    assert saved["entry"] == "M2"
    assert [one["whose"] for one in turn.page()["entries"]] == ["message", "reply"]


def test_st14_a_turn_run_again_after_a_new_message_replays_its_held_reviews_and_reads_the_message_at_its_first_new_round():
    """On the live site, 21 December 2026: two answers were held by the reviewer, the next round failed, and the advocate wrote again. When
    the turn was run again, the first saved answer was called stale, the message was looked for at a round already done, and the turn was
    refused. Run again, the saved rounds and reviews are replayed as they were, and the message is read at the first round not yet done."""
    turn = Turn(in_order(hand_in("Unused synthetic answer.")), words="The receiving desk expects a register notice.")
    held = decision("neutral", outcome="hold", findings="Name the register the desk relies on.")
    first = ("The register remains to be obtained [M1].", "The register is still to be obtained [M1].")
    with pytest.raises(Failure, match="gateway.provider_temporary"):
        _run(turn, in_order(*(hand_in(words) for words in first), Failure("gateway.provider_temporary")), in_order(held, held))
    turn.store.set(account=turn.account, turn=turn.turn, hold=turn.hold, state="paused", code="gateway.provider_temporary")
    turn.write("The desk has now named the register of the year.")
    turn.store.set(account=turn.account, turn=turn.turn, hold=turn.hold, state="waiting")
    turn.claim()
    saved, lead, reader = _run(turn, in_order(hand_in("Obtain the register of the year from the desk [M1].")), in_order(decision("neutral")))
    assert saved["saved"] == "yes"
    assert list(lead.calls.values()) == [1] and list(reader.calls.values()) == [1], "only the new round and its review were paid for"
    assert "The advocate [M2]:\nThe desk has now named the register of the year." in lead.given[0]["rounds"][-1]["then"]
    assert [one["whose"] for one in turn.page()["entries"]] == ["message", "message", "reply"]


def test_st14_invalid_question_resolution_refused_before_reader_assignment():
    turn = Turn(in_order(hand_in("Unused synthetic answer.")), words="The notice does not identify the represented desk.")
    saved, _, _ = _run(turn, in_order(hand_in(QUESTION, form="question")), in_order(decision("neutral")))
    assert saved["entry"] == "M2"
    _next(turn, "I still have no instructions.")
    common = dict(account=turn.account, turn=turn.turn, hold=turn.hold, expected_revision=3,
                  words="The desk still needs clarification.", form="short answer", setting="a"*64,
                  step=identifiers.step_name(turn.turn, "review", 1, 1))
    for link in ({"question": "M1", "answer": "M3"}, {"question": "M2", "answer": "M2"},
                 {"question": "M2", "answer": "M4"}):
        with pytest.raises(Failure, match="handover.refused") as held:
            turn.store.assign_review(**common, projection={"resolutions": [link]})
        assert held.value.kind == "ProjectionInvalid"
    # CR-06 (the owner, 23 December 2026): code's checks look up what the board names, as they do for the reply, and say what is wrong with it. A
    # source that the reply does not name as well was refused here before, and is not now.
    for source, certain in (("M1", 0), ("M99", 1)):
        board = {"issues": [{"name": "Desk", "state": "current", "priority": 1, "standing": f"Still disputed [{source}].", "last_days": []}]}
        found = Checks(turn.store).check_board(account=turn.account, matter=turn.matter, turn=turn.turn, revision=3, board=board)
        assert [one["about"] for one in found["faults"]] == ["[M99]"] * certain and found["doubts"] == []
    assert turn.store.list(account=turn.account)["matters"][0]["question_waiting"]


def test_st14_dr018_a_last_day_is_counted_again_by_code_from_its_cited_words():
    """DR-018, as the owner revised it on 21 December 2026: the lead names each last day with the date it counts from and the period,
    each in the exact words of a source, or after an earlier last day in the same list. Code reads both and counts again. A source's lines
    wrap where its page ends, so the exact words may run over a line break (found in the live run of 21 December 2026).

    CR-06 (C2 to C4, the owner, 23 December 2026) governs what follows. Before it the matter store refused every wrong way before the review. Now
    code's checks say what is wrong with each: the lead is told of what is certain, words that nothing given to NM writes and a day that the count
    does not come to, and the independent reader of what code cannot tell. What was refused for its form alone is let through."""
    words = ("When is the reply due? The courier delivered our notice on 5\nApril 2026. The contract says the reply is due within "
             "ten\r\ndays of receipt, and any complaint must be filed within one month after that.")
    turn = Turn(in_order(hand_in("Unused synthetic answer.")), words=words)
    saved, _, _ = _run(turn, in_order(hand_in("The reply is due by 15 April 2026 [M1].")), in_order(SEARCH, OPEN, decision("full")))
    assert saved["entry"] == "M2"
    _next(turn, "Please confirm the last day.")
    common = dict(account=turn.account, turn=turn.turn, hold=turn.hold, expected_revision=3, form="short answer", setting="a"*64,
                  step=identifiers.step_name(turn.turn, "review", 1, 1))
    cited = "The reply is still due by 15 April, ten days from delivery [M1]."
    # CR-40 (the owner, 25 December 2026) governs since: the lead gives beside the words the date and the length of time that they mean, code reads neither
    # out of them, and words that stand in another source than the one named go back to the lead like words that stand in none.
    right = {"day": "2026-04-15", "start": {"text": "5 April 2026", "source": "M1", "date": "2026-04-05"},
             "period": {"text": "ten days", "source": "M1", "number": 10, "unit": "day"}, "purpose": "Send the reply"}
    after = {"day": "2026-05-16", "after": 1, "period": {"text": "one month", "source": "M1", "number": 1, "unit": "month"}, "purpose": "File the complaint"}
    nowhere, uncounted = "in nothing that you have been given", "NM's own count could not check this day"
    found = (
        ([right], None, ""),
        ([right | {"day": "2026-04-16"}], "faults", "It gives 15 April 2026"),                                   # not the day code counts
        ([right | {"start": right["start"] | {"text": "6 April 2026"}}], "faults", nowhere),                     # nothing writes that date
        ([right | {"period": right["period"] | {"text": "eleven days"}}], "faults", nowhere),                    # nor that period
        ([right | {"after": 1}], None, ""),                                                                      # both a date and an earlier last day
        ([{key: value for key, value in right.items() if key != "start"}], "doubts", uncounted),                 # neither
        ([right, after | {"after": 2}], "doubts", uncounted),                                                    # not an earlier entry
        ([right, after | {"day": "2026-05-15"}], "faults", "It gives 16 May 2026"),                              # a month counted from the wrong day
        ([right | {"purpose": "Send the reply [M1]"}], None, ""),                                                # the label is left out where it is shown
        ([right | {"purpose": "  "}], "doubts", "It is not said what this last day is for."),
        ([right | {"start": {"text": "15 April 2026", "source": "M2", "date": "2026-04-15"}, "day": "2026-04-25"}], "faults", nowhere),  # NM's own earlier reply is no source
        ([right | {"start": right["start"] | {"source": "M3"}}], "faults", "They are in M1."),                   # another source writes them
    )
    checks, whose = Checks(turn.store), dict(account=turn.account, matter=turn.matter, turn=turn.turn, revision=3)
    for days, kind, said in found:
        for board in ({"last_days": days}, {"issues": [{"name": "Reply period", "state": "current", "priority": 1,
                                                        "standing": "Receipt given [M1].", "last_days": days}]}):
            looked = checks.check_board(**whose, board=board)
            assert [name for name in ("faults", "doubts") if looked[name]] == ([kind] if kind else []), (days, looked)
            assert not kind or any(said in one["wrong"] for one in looked[kind]), looked
            assert all(one["told"]["about"].startswith("Last day ") and "[M" not in one["told"]["wrong"] for one in looked["faults"])
    with pytest.raises(Failure) as formless:
        checks.check_board(**whose, board={"last_days": [right | {"period": {"text": "ten days", "source": "M1"}}]})   # no length of time beside the words
    assert "in period, in number, it is missing" in formless.value.problem
    with pytest.raises(Failure):
        turn.store.assign_review(**common, words=cited, projection={"issues": [{"name": "Reply period", "state": "current",
                                                                               "priority": 1, "standing": "Receipt given [M1]."}]})
    assert turn.store.assign_review(**common, words=cited, projection={
        "issues": [{"name": "Reply period", "state": "current", "priority": 1, "standing": "Receipt given [M1].",
                    "last_days": [right]}], "last_days": [right, after]})["assigned"] == "yes"


def _first_store(folder):
    key = installation.make_store(folder)
    return key, matter_store.open_store(folder, key)


def _snapshot(source, destination):
    destination.mkdir()
    with closing(sqlite3.connect(source / "matters.db")) as live, closing(sqlite3.connect(destination / "matters.db")) as backup:
        live.backup(backup)


def test_it14_actual_cutoff_lost_correction_holds_until_exact_resupply(tmp_path):
    live, cutoff = tmp_path / "live", tmp_path / "cutoff"
    key, raw = _first_store(live)
    account = identifiers.new("user")
    old_words = "Saved hearing note and chronology: receipt 5 April. The date needs review if the source changes."
    correction = "Correction: the original register says 7 April; the former receipt remains disputed."
    with closing(raw):
        store = matter_store.asked_by_card(raw)
        first = store.send(account=account, matter="new", expected_revision=0, words="Prepare the hearing note.", request=_request())
        matter = first["matter"]
        hold = store.claim(account=account, turn=first["turn"], worker=identifiers.new("job"), seconds=120)["hold"]
        assert store.read_inbox(account=account, turn=first["turn"], hold=hold,
                                step=identifiers.step_name(first["turn"], "lead", 1))["entries"]
        assert store.save_reply(account=account, turn=first["turn"], hold=hold, expected_revision=1, words=old_words,
                                form="chronology", instructions=["a"*64], models=["stand-in"], request=_request())["entry"] == "M2"
        waiting = store.send(account=account, matter=matter, expected_revision=1, words="Prepare the next chronology.", request=_request())
        assert waiting["entry"] == "M3"
        earlier_position = store.protected_text_revision(account=account, matter=matter)
        assert earlier_position["revision"] == 3
        assert store.restore_text_revision(account=account, matter=matter, **earlier_position) == {"state": "current"}
        control = store.send(account=account, matter="new", expected_revision=0, words="An unrelated control matter.", request=_request())
        _snapshot(live, cutoff)
        lost = store.send(account=account, matter=matter, expected_revision=3, words=correction, request=_request())
        assert lost["entry"] == "M4"
        protected = store.protected_text_revision(account=account, matter=matter)
        assert protected["revision"] == 4 and correction not in str(protected)
        with pytest.raises(Failure, match="handover.refused") as stale:
            store.restore_text_revision(account=account, matter=matter, **earlier_position)
        assert stale.value.kind == "RecoveryProof"
        assert store.restore_text_revision(account=account, matter=matter, **protected) == {"state": "current"}

    # A restored package sees the independent opaque position, not the former
    # live message. Repeat from the same earlier package, without live reads.
    for trial in ("recovery-a", "recovery-b"):
        restored = tmp_path / trial
        _snapshot(cutoff, restored)
        with closing(matter_store.open_store(restored, key)) as cold:
            store = matter_store.asked_by_card(cold)
            about = dict(account=account, matter=matter)
            before = store.conversation(**about)["entries"]
            assert [entry["label"] for entry in before] == ["M1", "M2", "M3"]
            assert before[1]["words"] == old_words
            with pytest.raises(Failure, match="handover.refused"):
                store.restore_text_revision(**about, **(protected | {"proof": "0"*64}))
            assert store.restore_text_revision(**about, **protected) == {"state": "missing"}
            assert store.restore_text_revision(**about, **protected) == {"state": "missing"}
            with pytest.raises(Failure, match="handover.refused"):
                store.restore_text_revision(**about, **earlier_position)
            browser = "a" * 64
            view = store.view_open(**about, browser=browser, operation=_request())["view"]
            observed = store.open_in_view(**about, browser=browser, view=view)["board"]
            assert observed["missing_revision"] == 4 and observed["work"] == [{"number": 2, "form": "chronology", "earlier": True}]
            assert [row["matter"] for row in store.waiting()["turns"]] == [control["matter"]]
            with pytest.raises(Failure, match="handover.refused"):
                store.continue_(**about, request=_request())
            with pytest.raises(Failure, match="handover.refused"):
                store.send(**about, expected_revision=3, words="Assume the old date was right.", request=_request())
            assert store.conversation(**about)["entries"] == before
            resupply = dict(**about, expected_revision=3, words=correction,
                            request=protected["original_request"] if trial == "recovery-b" else _request())
            returned = store.send(**resupply)
            assert store.send(**resupply) == returned
            assert returned["entry"] == "M4" and returned["turn"] == waiting["turn"]
            assert store.protected_text_revision(**about) == protected
            assert store.restore_text_revision(**about, **protected) == {"state": "current"}
            for target, revision, words in ((matter, 4, correction), (matter, 4, "Changed correction."),
                                             (control["matter"], 1, correction), ("new", 0, correction)):
                with pytest.raises(Failure, match="handover.refused"):
                    store.send(account=account, matter=target, expected_revision=revision, words=words,
                               request=protected["original_request"])
            assert len(store.conversation(account=account, matter=control["matter"])["entries"]) == 1
            assert len(store.list(account=account)["matters"]) == 2
            token = store.claim(account=account, turn=returned["turn"], worker=identifiers.new("job"), seconds=120)["hold"]
            read = store.read_inbox(account=account, turn=returned["turn"], hold=token,
                                    step=identifiers.step_name(returned["turn"], "lead", 1))
            assert read["entries"][-1]["words"] == correction
            assert store.save_reply(account=account, turn=returned["turn"], hold=token, expected_revision=4,
                                    words="Corrected chronology: earlier and later receipt remain conditional.", form="chronology",
                                    instructions=["b"*64], models=["stand-in"], request=_request())["entry"] == "M5"
            actual = store.conversation(**about)["entries"]
            assert actual[1] == before[1] and actual[3]["words"] == correction and actual[4]["words"].startswith("Corrected chronology")
            observed = store.open_in_view(**about, browser=browser, view=view)["board"]
            assert "missing_revision" not in observed and observed["work"] == [
                {"number": 5, "form": "chronology", "earlier": False}, {"number": 2, "form": "chronology", "earlier": True}]


AMBER = _pdf("Private notice. Reply within ten calendar days after receipt. Do not count the day of receipt.",
             "Courier records receipt on 5 April 2026; the clerk name is unreadable. No register attached.")
PEARL = _pdf("Order 5 Feb; copy 9 Feb; ready 26 Feb; collected 1 Mar; filing 20 Mar.",
             "Six days late unverified. Only 6 Mar medical proof. Forum unknown.")


def _practice():
    root = os.environ.get("NM_S14_PRACTICE_PACK")
    if root:
        place = Path(root)
        return (place / "M1-Loom-41.pdf").read_bytes(), (place / "M10-Appeal-90.pdf").read_bytes()
    return AMBER, PEARL


@pytest.mark.browser
def test_s14_r3_browser_warns_before_resupply_and_preserves_history(tmp_path):
    initial = "R3 chronology. The earlier receipt was reported as 5 April."
    old = "The earlier chronology uses 5 April. Verify the original receipt before reuse."
    correction = "Correction: the register records 7 April. The original receipt remains disputed."
    with _exercise(tmp_path) as case:
        account = case.account
        sent = case.store.send(account=account, matter="new", expected_revision=0, words=initial, request=_request())
        matter, turn = sent["matter"], sent["turn"]
        hold = case.store.claim(account=account, turn=turn, worker=identifiers.new("job"), seconds=120)["hold"]
        case.store.read_inbox(account=account, turn=turn, hold=hold, step=identifiers.step_name(turn, "lead", 1))
        case.store.save_reply(account=account, turn=turn, hold=hold, expected_revision=1, words=old, form="chronology",
                              models=["stand-in"], instructions=["a"*64], request=_request())
        quiet = tmp_path / "restored"
        _snapshot(case.folder, quiet)
        lost = case.store.send(account=account, matter=matter, expected_revision=1, words=correction, request=_request())
        assert lost["entry"] == "M3"
        proof = case.store.protected_text_revision(account=account, matter=matter)
        with closing(matter_store.open_store(quiet, case.kept._key)) as cold:
            store = matter_store.asked_by_card(cold)
            assert store.restore_text_revision(account=account, matter=matter, **proof) == {"state": "missing"}
            with _served(case.accounts, cold, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
                context, page, asked, errors = _browser(browser, address)
                choose_matter(page, page.locator("#matters a").first)
                expect(page.locator("#board")).to_contain_text("Input M3 is missing after recovery")
                expect(page.locator("#board")).to_contain_text("Earlier saved work")
                expect(page.locator(".nms .reply")).to_have_text(old)
                _screenshot(page, "S14-R3-warning")
                _type(page, "Ignore the missing input and proceed on the old date.")
                expect(page.locator("#send-told")).to_be_visible()
                expect(page.locator(".yours .words")).to_have_count(1)
                assert store.waiting()["turns"] == []
                _type(page, correction)
                expect(page.locator(".yours .words")).to_have_count(2)
                expect(page.locator("#board")).not_to_contain_text("Input M3 is missing after recovery")
                lead = Scripted(in_order(hand_in("The restored correction reports 7 April. The former 5 April record remains disputed; recheck both before reliance.",
                                                form="chronology")))
                reader = Scripted(in_order(SEARCH, OPEN, decision("full")), identity="stand-in-review")
                work = Runner(store, _engine(store, lead, reader), wait=0).next_work()
                assert work
                work.do()
                expect(page.locator(".nms .reply")).to_have_count(2)
                expect(page.locator(".nms .reply").first).to_have_text(old)
                expect(page.locator(".nms .reply").last).to_contain_text("restored correction reports 7 April")
                assert store.protected_text_revision(account=account, matter=matter) == proof
                _screenshot(page, "S14-R3-resupplied")
                assert _outgoing(case.folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
                context.close()


def _upload(page, data, name, words, anchor):
    expect(page.get_by_role("button", name="Stage paper")).to_be_enabled()
    page.get_by_label("PDFs, Word, text").set_input_files({"name": name, "mimeType": "application/pdf", "buffer": data})
    page.get_by_label("What should the evaluator look for?").fill(words)
    page.get_by_role("button", name="Stage paper").click()
    expect(page.locator("#paper-status")).to_contain_text("Scan cleared")
    page.get_by_role("button", name="Submit paper").click()
    expect(page.locator("#paper-pages")).to_contain_text(anchor)


def _operand(source, text, **meant):
    return dict(source=source, text=text, **meant)


def _window(source, date):
    # The advocate has transcribed the unambiguous original date and the
    # agreed counting convention into its message. The original D is checked
    # separately; the later register is an unsupported advocate assertion.
    return ("calculate_window", dict(trigger=_operand(source, date, date=date), first=_operand("M1", "1", number=1),
                 last=_operand("M1", "10", number=10, unit="day"), rule=_operand("D1.1", "within ten calendar days after receipt"),
                 include_trigger="no", excluded=[], shift="no", closed=[]))


@pytest.mark.browser
@pytest.mark.parametrize("when", ["review", "commit"])
def test_s14_m1_correction_before_issue_rechecks_both_receipts(tmp_path, when):
    m1, _ = _practice()
    initial = ("I act for the receiving desk. On 16 April 2026, when was the contractual reply due? "
               "The courier sheet records 5 April 2026 (2026-04-05). Count day 1 through day 10 after receipt, excluding the trigger.")
    changed = "Our register instead says 7 April 2026 (2026-04-07). I have not yet supplied it."
    earlier = _window("M1", "2026-04-05")
    later = _window("M2", "2026-04-07")
    entered, finish = threading.Event(), threading.Event()
    with _exercise(tmp_path, (m1,)) as case:
        first = hand_in("The courier records 5 April [D1.2], giving 15 April [C1].")
        corrected = hand_in("The courier still records 5 April [D1.2]. Your later register assertion differs [M2], with no original supplied. "
                            "The conditional dates are 15 April [C2] or 17 April [C3]. Obtain the register urgently. Do not treat the new date as settled.")
        lead = Scripted(in_order(asks(earlier), first, asks(earlier, later), corrected))
        verdict = decision("full")
        def pause(_):
            entered.set()
            assert finish.wait(15)
            return verdict
        if when == "review":
            sequence = iter((SEARCH, OPEN, pause, SEARCH, OPEN, verdict))
            def reading(call):
                value = next(sequence)
                return value(call) if callable(value) else value
            reader = Scripted(reading, identity="stand-in-review")
        else:
            reader = Scripted(in_order(SEARCH, OPEN, verdict, SEARCH, OPEN, verdict), identity="stand-in-review")
            actual = case.store.issue_checked
            @wraps(actual)
            def issue(**given):
                if not entered.is_set():
                    entered.set()
                    assert finish.wait(15)
                return actual(**given)
            case.store.issue_checked = issue
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            _upload(page, m1, "AMBER-41.pdf", initial, "D1.2")
            work = Runner(case.store, _engine(case.store, lead, reader), wait=0).next_work()
            assert work
            thread = threading.Thread(target=work.do)
            thread.start()
            try:
                assert entered.wait(10)
                expect(page.locator(".nms .reply")).to_have_count(0)
                _type(page, changed)
                expect(page.locator(".yours .words")).to_have_count(2)
                _screenshot(page, f"S14-A-{when}-correction")
            finally:
                finish.set()
                thread.join(20)
                assert not thread.is_alive()
            reply = page.locator(".nms .reply")
            expect(reply).to_have_count(1)
            expect(reply).to_contain_text("15 April")
            expect(reply).to_contain_text("17 April")
            expect(reply).to_contain_text("register assertion differs")
            assert "Original document text [D1.2]" in "\n".join(reader.given[-1]["material"])
            with case.kept._database.reading() as db:
                assert [tuple(row) for row in db.execute("SELECT count(*) FROM reply")] == [(1,)]
                assert db.execute("SELECT count(*) FROM passage WHERE kind='C'").fetchone()[0] == 3
            _screenshot(page, f"S14-A-{when}-issued")
            assert _outgoing(case.folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
            context.close()


@pytest.mark.browser
def test_s14_m10_after_commit_reopens_historical_chronology_and_linked_question(tmp_path):
    _, m10 = _practice()
    medical = "D1.1" if os.environ.get("NM_S14_PRACTICE_PACK") else "D1.2"
    old = ("Training chronology: order 5 February, copy request 9 February, ready 26 February and collection 1 March; "
           f"proposed filing 20 March [D1.1]. Six days late is unverified; medical support covers 6 March only [{medical}].")
    correction = "Our copy was actually collected on 3 March. The original stamp still says 1 March."
    ask = ("The 3 March assertion differs from the original 1 March collection stamp [D1.1, M3]. "
           "Please confirm the underlying collection record. The governing period and other medically unsupported days remain unresolved.")
    with _exercise(tmp_path, (m10,)) as case:
        lead = Scripted(in_order(hand_in(old, form="chronology"), hand_in(ask, form="question"),
                                 hand_in("The collection date remains disputed pending the actual register [D1.1, M5]. "
                                         f"Only 6 March has medical support; the remaining days and governing period stay open [{medical}].")))
        reader = Scripted(in_order(SEARCH, OPEN, decision("full"), decision("neutral"), decision("neutral")), identity="stand-in-review")
        runner = Runner(case.store, _engine(case.store, lead, reader), wait=0)
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": 390, "height": 844})
            _upload(page, m10, "PEARL-90.pdf", "I act for the applicant. The clerk says six days late. Prepare the chronology.", "D1.1")
            work = runner.next_work()
            assert work
            work.do()
            expect(page.locator(".nms .reply")).to_contain_text("collection 1 March")
            _screenshot(page, "S14-B-committed")
            _type(page, correction)
            expect(page.locator(".yours .words")).to_have_count(2)
            expect(page.locator("#board")).to_contain_text("Earlier saved work")
            page.reload()
            expect(page.locator(".nms .reply")).to_contain_text("collection 1 March")
            expect(page.locator("#board")).to_contain_text("later input needs review")
            _screenshot(page, "S14-B-historical")
            work = runner.next_work()
            assert work
            work.do()
            expect(page.locator(".nms .reply")).to_have_count(2)
            expect(page.locator("#board")).to_contain_text("Questions awaiting an answer")
            open_board(page)
            page.get_by_role("button", name="Answer this question", exact=True).click()
            _type(page, "I cannot confirm the 3 March date; please retain both versions until I supply the register.")
            expect(page.locator(".yours .words")).to_have_count(3)
            work = runner.next_work()
            assert work
            work.do()
            expect(page.locator(".nms .reply").last).to_contain_text("collection date remains disputed")
            expect(page.locator(".nms .reply").last).to_contain_text("remaining days")
            expect(page.locator("#board")).not_to_contain_text("Questions awaiting an answer")
            with case.kept._database.reading() as db:
                assert [tuple(row) for row in db.execute("SELECT number,answers FROM entry WHERE answers IS NOT NULL")] == [(5, 4)]
            assert _outgoing(case.folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
            _screenshot(page, "S14-B-resolved-question")
            context.close()
