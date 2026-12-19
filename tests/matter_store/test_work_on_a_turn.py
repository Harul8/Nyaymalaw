"""The steps of a turn, its inbox, its reply, and what the page sees of them: H7, H16, H26 and H28
(docs/03_design/part-05-matter-store.md, section 7)."""
import sqlite3
import threading
import time
from contextlib import closing, suppress
from datetime import timedelta

import pytest

from nm import matter_store, records
from nm.shared import clock, identifiers
from nm.shared.failures import Failure


@pytest.fixture
def turn(store, advocate):
    return ATurn(store, advocate)


class ATurn:
    """A message sent, and its turn claimed by a worker."""

    def __init__(self, store, advocate, words="Can my client still sue?", matter="new"):
        self.store, self.sent = store, advocate.send(words, matter)
        self.account, self.matter, self.turn = advocate.account, self.sent["matter"], self.sent["turn"]
        self.about = {"account": self.account, "turn": self.turn}
        self.hold = store.claim(**self.about, worker=identifiers.new("job"), seconds=120)["hold"]

    def step(self, stage="lead", number=1):
        return identifiers.step_name(self.turn, stage, number)

    def reply(self, words="Yes, until 4 May 2027.", request=None, **more):
        return self.store.save_reply(**self.about, hold=more.pop("hold", self.hold), expected_revision=more.pop("expected_revision", int(self.sent["entry"][1:])), words=words, form="short answer", instructions=["a" * 64],
                                     models=["a-model"], request=request or identifiers.new("request"), **more)

    def page(self, after=0, wait=0):
        return self.store.open(account=self.account, matter=self.matter, after=after, wait=wait)


# ------------------------------------------------------------------------------------------------------------------ H28, a step ---

def test_a_step_saved_as_done_keeps_its_first_saving(store, turn):
    about = {**turn.about, "step": turn.step()}
    assert store.find_step(**about)["state"] == "none"
    store.save_step(**about, state="started")
    assert (store.find_step(**about)["state"], store.find_step(**about)["attempt"]) == ("started", 1)
    assert store.save_step(**about, state="done", produced="first", tokens_in=10, tokens_out=5, cost=70) == {"saved": "saved"}
    assert store.save_step(**about, state="done", produced="second", cost=70) == {"saved": "already", "produced": "first"}
    assert store.save_step(**about, state="started") == {"saved": "already", "produced": "first"}
    assert store.find_step(**about) == {"state": "done", "attempt": 1, "code": None, "produced": "first", "working": None, "model": None}


def test_a_step_that_failed_may_be_tried_again_and_each_start_is_counted(store, turn):
    about = {**turn.about, "step": turn.step()}
    for attempt in (1, 2, 3):
        store.save_step(**about, state="started")
        store.save_step(**about, state="failed", code="gateway.provider_temporary")
        assert store.find_step(**about) == {"state": "failed", "attempt": attempt, "code": "gateway.provider_temporary",
                                            "produced": None, "working": None, "model": None}
    store.save_step(**about, state="started")
    store.save_step(**about, state="done", produced="at last")
    assert store.find_step(**about)["attempt"] == 4 and store.find_step(**about)["code"] is None


def test_a_step_of_another_turn_is_refused(store, turn):
    with pytest.raises(Failure) as caught:
        store.save_step(**turn.about, step=identifiers.step_name(identifiers.new("turn"), "lead", 1), state="started")
    assert caught.value.field == "step"


def test_a_call_that_ends_after_stop_is_still_saved(store, turn):
    store.save_step(**turn.about, step=turn.step(), state="started")
    store.stop(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
    assert store.save_step(**turn.about, step=turn.step(), state="done", produced="paid for", cost=900)["saved"] == "saved"


# -------------------------------------------------------------------------------------------------------------- H16, the inbox ---

def test_each_message_is_read_once_and_the_same_step_run_again_reads_the_same(store, advocate, turn):
    def read(number):
        return [one["words"] for one in store.read_inbox(**turn.about, hold=turn.hold, step=turn.step("lead", number))["entries"]]
    assert read(1) == ["Can my client still sue?"]
    advocate.send("The notice was on 4 May.", turn.matter)
    assert read(2) == ["The notice was on 4 May."] == read(2)
    assert read(1) == ["Can my client still sue?"], "a step run again is given what it was given before, and nothing newer"
    assert read(3) == []


def test_a_message_that_comes_after_a_step_is_done_is_kept_for_the_next_one(store, advocate, turn):
    """A turn run again after a crash asks for its first step's messages once more. What came since must not be lost among them."""
    about = {**turn.about, "step": turn.step()}
    assert len(store.read_inbox(**about, hold=turn.hold)["entries"]) == 1
    advocate.send("The notice was on 4 May.", turn.matter)
    assert len(store.read_inbox(**about, hold=turn.hold)["entries"]) == 2, "a step not yet done may still read it"
    store.save_step(**about, state="started")
    store.save_step(**about, state="done", produced="paid for")
    advocate.send("And she paid the rent.", turn.matter)
    assert len(store.read_inbox(**about, hold=turn.hold)["entries"]) == 2
    assert [one["words"] for one in store.read_inbox(**turn.about, hold=turn.hold, step=turn.step("lead", 2))["entries"]] == ["And she paid the rent."]


# ------------------------------------------------------------------------------------------------------------- H26, the reply ---

def test_the_reply_ends_the_turn_and_names_the_matter(store, advocate, turn):
    store.read_inbox(**turn.about, hold=turn.hold, step=turn.step())
    assert turn.reply(name="Kondapur tenancy") == {"saved": "yes", "state": "done", "entry": "M2"}
    page = turn.page()
    assert [(one["label"], one["whose"], one["words"]) for one in page["entries"]][1:] == [("M2", "reply", "Yes, until 4 May 2027.")]
    assert (page["turn"], page["name"]) == ("done", "Kondapur tenancy")
    later = ATurn(store, advocate, "And the costs?", turn.matter)
    store.read_inbox(**later.about, hold=later.hold, step=later.step())
    later.reply("They follow the event.", name="Another name")
    assert later.page()["name"] == "Kondapur tenancy", "only the first reply names it"


def test_the_same_reply_saved_twice_is_one_reply(store, turn):
    store.read_inbox(**turn.about, hold=turn.hold, step=turn.step())
    request = identifiers.new("request")
    assert turn.reply(request=request) == turn.reply(request=request)
    assert len(turn.page()["entries"]) == 2


def test_a_message_that_comes_as_the_reply_is_saved_starts_a_turn_of_its_own(store, advocate, turn):
    # S3 supersedes the former next-turn expectation: the old answer must not be published.
    store.read_inbox(**turn.about, hold=turn.hold, step=turn.step())
    correction = advocate.send("Wait: the notice was on 4 May.", turn.matter)
    assert turn.reply() == {"saved": "no", "state": "running", "stale": "yes"}
    assert [one["whose"] for one in turn.page()["entries"]] == ["message", "message"]
    read = store.read_inbox(**turn.about, hold=turn.hold, step=turn.step("lead", 2))
    assert [one["words"] for one in read["entries"]] == ["Wait: the notice was on 4 May."]
    assert turn.reply("Corrected answer.", expected_revision=int(correction["entry"][1:])) == {
        "saved": "yes", "state": "done", "entry": "M3"}
    assert [one["whose"] for one in turn.page()["entries"]] == ["message", "message", "reply"]
    assert store.waiting()["turns"] == []


def test_no_reply_is_saved_by_a_worker_that_lost_the_turn_or_after_stop(store, turn):
    assert turn.reply(hold=turn.hold + 1) == {"saved": "no", "state": "running"}
    store.stop(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
    assert turn.reply() == {"saved": "no", "state": "stopped"}
    assert [one["whose"] for one in turn.page()["entries"]] == ["message"]


# ---------------------------------------------------------------------------------------------------------- H7, what the page sees ---

def test_the_page_follows_by_the_number_of_the_last_change(store, turn):
    first = turn.page()
    assert turn.page(first["last"])["entries"] == [] == turn.page(first["last"])["progress"]
    store.save_step(**turn.about, step=turn.step(), state="started", line="Reading what you wrote")
    news = turn.page(first["last"])
    assert news["progress"] == ["Reading what you wrote"] and news["entries"] == [] and news["last"] > first["last"]
    store.read_inbox(**turn.about, hold=turn.hold, step=turn.step())
    turn.reply()
    assert [one["whose"] for one in turn.page(news["last"])["entries"]] == ["reply"]


def test_a_page_that_waits_is_told_as_soon_as_there_is_news(store, turn):
    last = turn.page()["last"]
    threading.Timer(0.2, lambda: store.save_step(**turn.about, step=turn.step(), state="started", line="Reading")).start()
    began = time.monotonic()
    assert turn.page(last, wait=20)["progress"] == ["Reading"] and time.monotonic() - began < 5
    began = time.monotonic()
    assert turn.page(turn.page()["last"], wait=1)["progress"] == [] and 0.9 < time.monotonic() - began < 5


def test_the_list_shows_the_latest_first_and_what_waits_in_each(store, advocate, another, turn):
    other = advocate.send("My client bought a plot in 2011 and the seller's son now says that the sale deed was never signed by his father.")
    listed = store.list(account=advocate.account)["matters"]
    assert [(one["matter"], one["doing"], one["new_reply"]) for one in listed] == [(other["matter"], "waiting", False), (turn.matter, "running", False)]
    assert listed[0]["name"] == "My client bought a plot in 2011 and the seller's son now says that the sale…"
    store.read_inbox(**turn.about, hold=turn.hold, step=turn.step())
    turn.page()
    turn.reply()
    assert {one["matter"]: one["new_reply"] for one in store.list(account=advocate.account)["matters"]} == {other["matter"]: False, turn.matter: True}
    # S3 H5/H7 follow and open are observations, not acknowledgements.
    turn.page()
    assert {one["matter"]: one["new_reply"] for one in store.list(account=advocate.account)["matters"]} == {other["matter"]: False, turn.matter: True}
    assert store.list(account=another.account)["matters"] == []


# ----------------------------------------------------------------------------------------------------------------- what is recorded ---

def test_a_look_that_finds_no_news_leaves_nothing_in_the_records(real, folder):
    """DR-025: the three calls that only look, which NM makes all day."""
    records.open_book("worker", folder)
    try:
        store, account = matter_store.asked_by_card(real), identifiers.new("user")

        def recorded(call, **given):
            before = written()
            with suppress(Failure):
                call(**given)
            return written()[len(before):]

        def written():
            with closing(sqlite3.connect(folder / "records.db")) as db:
                return db.execute("SELECT edge, outcome, code FROM event ORDER BY rowid").fetchall()

        found, nothing, whole = [("end", "done", None)], [], [("start", None, None), ("end", "done", None)]
        assert recorded(store.waiting) == recorded(store.running) == nothing
        sent = store.send(expected_revision=0, account=account, matter="new", words="Can my client still sue?", request=identifiers.new("request"))
        assert recorded(store.waiting) == found
        assert recorded(store.open, account=account, matter=sent["matter"]) == found
        last = store.open(account=account, matter=sent["matter"])["last"]
        assert recorded(store.open, account=account, matter=sent["matter"], after=last, wait=1) == nothing
        assert recorded(store.open, account=identifiers.new("user"), matter=sent["matter"], after=last) == [("end", "refused", "access.not_yours")]
        now = clock.now()
        with clock.set_to(now):
            store.claim(account=account, turn=sent["turn"], worker=identifiers.new("job"), seconds=60)
            assert recorded(store.running) == nothing, "its worker still holds it"
        with clock.set_to(now + timedelta(seconds=61)):
            assert recorded(store.running) == found
        # 4G event clock. A backward jump cannot permit a new effect, including after a quiet poll.
        with clock.set_to(now), pytest.raises(Failure, match="records.unwritable"):
            store.list(account=account)
        with clock.set_to(now + timedelta(seconds=62)):
            assert recorded(store.list, account=account) == whole, "every other call writes its start and its end"
    finally:
        records.close()
