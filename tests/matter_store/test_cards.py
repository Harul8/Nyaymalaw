"""Each card of the matter store, on the real store and on its stand-in (docs/03_design/part-05-matter-store.md, section 7)."""
import itertools
import threading
from datetime import timedelta

import pytest

from nm import matter_store
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from standins import matter_store as standin


A_SECTION = {"kind": "P", "document": "LIMITATION_3", "points_to": "The Limitation Act, 1963, section 3", "words": "The words."}


def code_of(call, **given):
    with pytest.raises(Failure) as caught:
        call(**given)
    return caught.value.code


def claim(store, sent, account, seconds=120):
    return store.claim(account=account, turn=sent["turn"], worker=identifiers.new("job"), seconds=seconds)


# --------------------------------------------------------------------------------------------------- H3, add to the conversation ---

def test_a_message_starts_a_matter_and_puts_its_turn_in_line(store, advocate):
    sent = advocate.send()
    assert (sent["entry"], sent["joined"], sent["state"], sent["ahead"]) == ("M1", "new turn", "waiting", 0)
    read = store.conversation(account=advocate.account, matter=sent["matter"])["entries"]
    assert [(one["label"], one["whose"], one["words"]) for one in read] == [("M1", "message", "Can my client still sue?")]
    assert [one["turn"] for one in store.waiting()["turns"]] == [sent["turn"]]


def test_the_same_message_sent_twice_is_saved_once_and_answered_the_same(store, advocate):
    request = identifiers.new("request")
    first, again = advocate.send(request=request), advocate.send(request=request)
    assert first == again
    assert len(store.conversation(account=advocate.account, matter=first["matter"])["entries"]) == 1
    assert len(store.waiting()["turns"]) == 1


def test_a_request_number_of_another_account_gives_away_nothing(store, advocate, another):
    request = identifiers.new("request")
    mine, theirs = advocate.send("Mine.", request=request), another.send("Theirs.", request=request)
    assert mine["matter"] != theirs["matter"] and mine["turn"] != theirs["turn"]


def test_a_request_number_is_not_used_for_two_different_things(store, advocate):
    request = identifiers.new("request")
    sent = advocate.send(request=request)
    assert code_of(store.stop, account=advocate.account, matter=sent["matter"], request=request) == "handover.refused"


def test_a_message_to_an_open_turn_joins_it(store, advocate):
    first = advocate.send()
    second = advocate.send("The notice was on 4 May, not 4 March.", first["matter"])
    assert (second["entry"], second["turn"], second["joined"]) == ("M2", first["turn"], "open turn")
    assert len(store.waiting()["turns"]) == 1


def test_each_turn_is_told_how_many_wait_ahead(store, advocate, another):
    assert [advocate.send()["ahead"], another.send()["ahead"], advocate.send()["ahead"]] == [0, 1, 2]


@pytest.mark.parametrize("words", ["", "   \n\t"])
def test_a_message_with_nothing_in_it_is_refused_and_starts_nothing(store, advocate, words):
    assert code_of(advocate.send, words=words) == "handover.refused"
    assert store.waiting()["turns"] == []


def test_an_answer_must_name_a_question_nm_asked(store, advocate):
    sent = advocate.send()
    assert code_of(advocate.send, words="Yes.", matter=sent["matter"], answers="M1") == "handover.refused"


# ------------------------------------------------------------------------------------------ one account never sees another's matter ---

def test_another_account_s_matter_reads_as_one_that_does_not_exist(store, advocate, another):
    sent = advocate.send()
    theirs, nothing = {"account": another.account, "matter": sent["matter"]}, {"account": another.account, "matter": identifiers.new("matter")}
    step = identifiers.step_name(sent["turn"], "lead", 1)
    for call, more in ((store.conversation, {}), (store.disputes, {}), (store.resolve, {"label": "M1"}), (store.open, {}),
                       (store.passage, {"entry": "M1", "source": 1}),
                       (store.name_dispute, {"name": "Limitation"}), (store.shown, {"turn": sent["turn"], "step": step, "labels": ["M1"]}),
                       (store.give_out, {"library": "v1", "passages": [A_SECTION]}),
                       (store.stop, {"request": identifiers.new("request")}), (store.continue_, {"request": identifiers.new("request")}),
                       (store.send, {"words": "Hello", "expected_revision": 1, "request": identifiers.new("request")})):
        answers = set()
        for given in (theirs, nothing):
            with pytest.raises(Failure) as caught:
                call(**given, **more)
            answers.add((caught.value.code, str(caught.value)))
        assert answers == {("access.not_yours", "access.not_yours")}
    assert len(store.conversation(account=advocate.account, matter=sent["matter"])["entries"]) == 1


def test_the_owner_is_told_apart_a_matter_of_another_account_and_one_that_is_nowhere(store, advocate, another):
    sent = advocate.send()
    for matter, kind in ((sent["matter"], "AnotherAccounts"), (identifiers.new("matter"), "NotFound")):
        with pytest.raises(Failure) as caught:
            store.conversation(account=another.account, matter=matter)
        assert caught.value.kind == kind


def test_another_account_s_turn_cannot_be_claimed(store, advocate, another):
    assert code_of(claim, store=store, sent=advocate.send(), account=another.account) == "access.not_yours"


# ---------------------------------------------------------------------------------------------------------------- H23, labels ---

def test_the_same_source_always_gets_the_same_label_in_the_order_of_first_use(store, advocate):
    matter = advocate.send()["matter"]

    def give(*sources):
        return [one["label"] for one in store.give_out(account=advocate.account, matter=matter, library="acts 1", passages=[
            {"kind": kind, "document": document, "place": place[0] if place else None, "points_to": "As a reader knows it", "words": "The words."}
            for kind, document, *place in sources])["given"]]
    assert give(("P", "LIMITATION_3"), ("P", "LIMITATION_Article_54"), ("P", "LIMITATION_3")) == ["P1", "P2", "P1"]
    assert give(("J", "A_VS_B", "17"), ("J", "C_VS_D", "4")) + give(("J", "A_VS_B", "17A")) == ["J1.17", "J2.4", "J1.17A"]


def test_a_label_gives_the_words_it_was_given_with_even_after_the_library_changes(store, advocate):
    matter = advocate.send()["matter"]
    given = {"account": advocate.account, "matter": matter}
    for library, words, label in (("acts 1", "As it was.", "P1"), ("acts 2", "As it is now.", "P2")):
        assert store.give_out(**given, library=library, passages=[{**A_SECTION, "words": words}])["given"] == [
            {"label": label, "words": words}]
    assert store.resolve(**given, label="P1") == {"label": "P1", "points_to": "The Limitation Act, 1963, section 3", "words": "As it was.",
                                                  "library": "acts 1", "document": "LIMITATION_3", "place": None}
    assert store.resolve(**given, label="P2")["words"] == "As it is now."
    assert code_of(store.give_out, **given, library="acts 2", passages=[{**A_SECTION, "words": "Conflicting words"}]) == "handover.refused"


def test_a_reply_gives_what_it_cites_by_name_and_each_source_can_be_opened(store, advocate):
    sent = advocate.send("My note says [P1].")
    about = {"account": advocate.account, "matter": sent["matter"]}
    store.give_out(**about, library="acts 1", passages=[A_SECTION])
    hold = claim(store, sent, advocate.account)["hold"]
    store.read_inbox(account=advocate.account, turn=sent["turn"], hold=hold, step=identifiers.step_name(sent["turn"], "lead", 1))
    store.save_reply(account=advocate.account, turn=sent["turn"], hold=hold, expected_revision=1, words="So it is [M1, P1], and again [P1]. Never given: [P9].",
                     form="short answer", name=None,
                     instructions=["a" * 64], models=["stand-in"], request=identifiers.new("request"))
    message, reply = store.open(**about)["entries"]
    assert message["cites"] == [], "what the advocate types is theirs"
    assert reply["cites"] == [{"label": "M1", "called": "the advocate's message"}, {"label": "P1", "called": A_SECTION["points_to"]}]
    assert store.passage(**about, entry="M2", source=1) == {"called": "the advocate's message", "words": "My note says [P1]."}
    assert store.passage(**about, entry="M2", source=2) == {"called": A_SECTION["points_to"], "words": A_SECTION["words"], "edition": "acts 1"}
    for entry, source in (("M2", 3), ("M1", 1), ("M7", 1)):
        assert code_of(store.passage, **about, entry=entry, source=source) == "handover.refused"


def test_a_paragraph_belongs_to_a_judgment_and_to_nothing_else(store, advocate):
    given = {"account": advocate.account, "matter": advocate.send()["matter"], "library": "acts 1"}
    for wrong in ({**A_SECTION, "place": "3"}, {**A_SECTION, "kind": "J"}):
        assert code_of(store.give_out, **given, passages=[A_SECTION, wrong]) == "handover.refused"
    assert code_of(store.resolve, account=advocate.account, matter=given["matter"], label="P1") == "handover.refused", "none of them was kept"


def test_a_label_never_given_is_refused_by_name(store, advocate):
    matter = advocate.send()["matter"]
    for label in ("P1", "J1.1", "X1", "M2"):
        assert code_of(store.resolve, account=advocate.account, matter=matter, label=label) == "handover.refused"


def test_a_dispute_has_its_label_at_once_and_is_marked_proposed(store, advocate):
    matter = advocate.send()["matter"]
    given = {"account": advocate.account, "matter": matter}
    assert store.name_dispute(**given, name="Is the suit in time?")["label"] == "X1"
    assert store.name_dispute(**given, name="Was the agreement ended?")["label"] == "X2"
    assert store.name_dispute(**given, name="Is the suit  in time? ")["label"] == "X1"
    assert [(one["label"], one["name"], one["state"]) for one in store.disputes(**given)["disputes"]] == [
        ("X1", "Is the suit in time?", "proposed"), ("X2", "Was the agreement ended?", "proposed")]
    assert store.resolve(**given, label="X2")["words"] == "Was the agreement ended?"


def test_only_labels_that_were_given_can_be_shown(store, advocate):
    sent = advocate.send()
    given = {"account": advocate.account, "matter": sent["matter"], "turn": sent["turn"], "step": identifiers.step_name(sent["turn"], "lead", 1)}
    assert store.shown(**given, labels=["M1"]) == {} == store.shown(**given, labels=["M1"])
    assert code_of(store.shown, **given, labels=["M1", "P9"]) == "handover.refused"


# ------------------------------------------------------------------------------------------------------------ H48, keep the turns ---

def test_two_workers_claim_the_same_turn_and_exactly_one_has_it(store, advocate):
    for _ in range(20):
        sent, answers = advocate.send(), []
        ready = threading.Barrier(2)

        def take():
            ready.wait()
            answers.append(claim(store, sent, advocate.account)["got"])
        both = [threading.Thread(target=take) for _ in range(2)]
        for one in both:
            one.start()
        for one in both:
            one.join()
        assert sorted(answers) == ["already taken", "claimed"]


def test_a_worker_that_slept_past_its_hold_can_do_nothing_more_with_the_turn(store, advocate):
    sent = advocate.send()
    about = {"account": advocate.account, "turn": sent["turn"]}
    old = claim(store, sent, advocate.account)["hold"]
    assert store.renew(**about, hold=old, seconds=120) == {"held": "yes", "state": "running", "calls": 0, "cost": 0}
    with clock.set_to(clock.now() + timedelta(minutes=3)):
        assert [one["run_out"] for one in store.running()["turns"]] == ["yes"]
        assert store.renew(**about, hold=old, seconds=120)["held"] == "no"
        assert store.set(**about, hold=old, state="done")["done"] == "no"
        assert store.set(**about, hold=old, state="waiting")["done"] == "yes"
        new = claim(store, sent, advocate.account)["hold"]
        assert new == old + 1
        assert store.set(**about, hold=old, state="waiting")["done"] == "no"
        assert store.renew(**about, hold=new, seconds=120)["held"] == "yes"


def test_a_turn_put_back_to_wait_keeps_its_place_and_one_continued_joins_the_end(store, advocate, another):
    first, second = advocate.send(), another.send()
    hold = claim(store, first, advocate.account)["hold"]
    store.set(account=advocate.account, turn=first["turn"], hold=hold, state="waiting")
    assert [one["turn"] for one in store.waiting()["turns"]] == [first["turn"], second["turn"]]
    about = {"account": advocate.account, "matter": first["matter"]}
    assert store.stop(**about, request=identifiers.new("request"))["state"] == "stopped"
    assert store.continue_(**about, request=identifiers.new("request"))["state"] == "waiting"
    assert [one["turn"] for one in store.waiting()["turns"]] == [second["turn"], first["turn"]]


def test_stop_takes_the_turn_from_its_worker_and_a_message_continues_it(store, advocate):
    sent = advocate.send()
    hold = claim(store, sent, advocate.account)["hold"]
    store.stop(account=advocate.account, matter=sent["matter"], request=identifiers.new("request"))
    assert store.renew(account=advocate.account, turn=sent["turn"], hold=hold, seconds=120) == {"held": "no", "state": "stopped", "calls": 0, "cost": 0}
    again = advocate.send("Go on, but leave out the second point.", sent["matter"])
    # S3: a correction does not grant an implicit Continue after Stop.
    assert (again["turn"], again["state"], again["joined"]) == (sent["turn"], "stopped", "open turn")
    assert store.waiting()["turns"] == []
    assert store.continue_(account=advocate.account, matter=sent["matter"], request=identifiers.new("request"))["state"] == "waiting"


def test_a_paused_turn_says_why_and_a_finished_one_makes_room_for_the_next(store, advocate):
    sent = advocate.send()
    about = {"account": advocate.account, "turn": sent["turn"], "hold": claim(store, sent, advocate.account)["hold"]}
    assert code_of(store.set, **about, state="paused") == "handover.refused"
    assert code_of(store.set, **about, state="done", code="turn.safety_stop") == "handover.refused"
    assert store.set(**about, state="done") == {"done": "yes", "state": "done"}
    assert advocate.send("And the costs?", sent["matter"])["turn"] != sent["turn"]


@pytest.mark.parametrize("task", ["stop", "continue_"])
def test_stop_and_continue_need_a_turn_they_can_act_on(store, advocate, task):
    sent = advocate.send()
    about = {"account": advocate.account, "matter": sent["matter"]}
    if task == "stop":
        store.set(account=advocate.account, turn=sent["turn"], hold=claim(store, sent, advocate.account)["hold"], state="done")
    assert code_of(getattr(store, task), **about, request=identifiers.new("request")) == "handover.refused"


# -------------------------------------------------------------------------------------------------------------- the stand-in alone ---

def test_the_stand_in_fails_when_it_is_told_to_and_then_works():
    store = matter_store.asked_by_card(standin.make("store.busy", "store.write_failed"))
    given = {"account": identifiers.new("user"), "matter": "new", "words": "Hello", "expected_revision": 0, "request": identifiers.new("request")}
    assert [code_of(store.send, **given), code_of(store.send, **given)] == ["store.busy", "store.write_failed"]
    assert store.send(**given)["entry"] == "M1"


def test_every_strict_field_is_refused_when_it_is_wrong_and_the_refusal_names_it(store, advocate):
    from nm.matter_store.cards import ALL
    tried = 0
    # A provider may expose a more specific public name than the card task
    # (e.g. H86 prepare is delete_prepare). Use the actual verified card binding.
    bindings = {receiver.card: receiver for receiver in vars(store).values()}
    for card, (task, one) in itertools.chain.from_iterable(((card, pair) for pair in card.tasks.items()) for card in ALL):
        call = bindings[(card.number, card.version, task)]
        for name, field in one.takes.items():
            if field.kind.strict and field.required:
                with pytest.raises(Failure) as caught:
                    call(**{name: object() if name == wrong else _right(other.kind) for wrong in [name] for name, other in one.takes.items()})
                assert (caught.value.code, caught.value.field) == ("handover.refused", name), (card.number, task)
                tried += 1
    assert tried > 30


def _right(kind):
    """Some value that fits, found by trying one of each sort."""
    turn = identifiers.new("turn")
    for value in ("some words", identifiers.new("paper"), identifiers.new("user"), identifiers.new("matter"), turn, identifiers.new("request"), identifiers.new("job"), identifiers.new("event"), identifiers.new("entry"), identifiers.new("folder"), identifiers.new("file"), identifiers.new("feedback"), "word", "pdf", "All work", "helpful", clock.now(),
                  identifiers.step_name(turn, "lead", 1), "M1", "P1", "X1", "C1", "S1.1", "D1.1", 1, True, ["M1"], "new", "P", "waiting",
                  "store.busy", "17", "medium", "short answer", "started", "stop", "neutral", "a" * 64, ["a" * 64], ["a-model"],
                  [identifiers.step_name(turn, "review-source", 1, 1, 1)], [A_SECTION],
                  [{"length": 1, "digest": "a" * 64}], {"name":"invented.docx","data":"AA==","digest":"a"*64}, [{"source":"P1","name":"invented source"}], [identifiers.new("paper")], "question", "seal", [{"anchor": "D1.1"}], [{"anchor": "D1.1", "text": "words", "status": "read"}], ["S1.1"], {}, "pass", [], "fact", {"text": "some words", "source": "M1"},
                  {"day": "2027-01-01", "period": {"text": "fifteen days", "source": "M1", "number": 15, "unit": "day"}, "purpose": "to reply"}):
        if kind.problem(value) is None:
            return value
    raise AssertionError(kind.says)
