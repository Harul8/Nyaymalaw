"""The lead's rounds, with the scripted model (docs/03_design/part-07-engine.md, section 8)."""
import pytest

from nm import matter_store
from nm.engine import Engine
from nm.shared import identifiers
from nm.shared.failures import Failure
from standins import matter_store as standin_store
from standins.gateway import Scripted, hand_in, in_order


class Turn:
    """A message sent, its turn claimed, and the engine run for it as often as asked."""

    def __init__(self, script, words="Can my client still sue?"):
        self.store = matter_store.asked_by_card(standin_store.make())
        self.account, self.model = identifiers.new("user"), Scripted(script)
        sent = self.write(words, "new")
        self.matter, self.turn = sent["matter"], sent["turn"]
        self.claim()

    def write(self, words, matter=None):
        return self.store.send(account=self.account, matter=matter or self.matter, words=words, request=identifiers.new("request"))

    def claim(self):
        self.hold = self.store.claim(account=self.account, turn=self.turn, worker=identifiers.new("job"), seconds=120)["hold"]

    def run(self):
        return Engine(self.store, self.model).run_turn(account=self.account, matter=self.matter, turn=self.turn, hold=self.hold)

    def crashed(self):
        """The worker is gone, and another takes the turn up again."""
        self.store.set(account=self.account, turn=self.turn, hold=self.hold, state="waiting")
        self.claim()

    def page(self):
        return self.store.open(account=self.account, matter=self.matter)


def read(call):
    return "\n\n".join(call["material"])


def test_a_message_gets_one_reply_from_one_call():
    turn = Turn(in_order(hand_in("Yes, until 4 May 2027.", name="Kondapur tenancy")))
    assert turn.run() == {"saved": "yes", "entry": "M2"}
    page = turn.page()
    assert [(one["whose"], one["words"]) for one in page["entries"]] == [("message", "Can my client still sue?"), ("reply", "Yes, until 4 May 2027.")]
    assert (page["name"], page["turn"], page["progress"]) == ("Kondapur tenancy", "done", ["Reading what you wrote"])
    assert list(turn.model.calls.values()) == [1]
    assert "The advocate [M1]:\nCan my client still sue?" in read(turn.model.given[0]) and ", in India." in read(turn.model.given[0])


def test_a_message_that_comes_while_it_works_is_read_before_anything_is_shown():
    def writes_meanwhile(call, replies=iter((hand_in("Yes."), hand_in("No: it was on 4 May.")))):
        if call["step"].endswith("/1"):
            turn.write("The notice was on 4 May.")
            assert all(one["whose"] == "message" for one in turn.page()["entries"])
        return next(replies)
    turn = Turn(writes_meanwhile)
    turn.run()
    assert [one["words"] for one in turn.page()["entries"]] == ["Can my client still sue?", "The notice was on 4 May.", "No: it was on 4 May."]
    second = read(turn.model.given[1])
    assert "The notice was on 4 May." in second and "You handed in" in second and "The notice was on 4 May." not in read(turn.model.given[0])
    assert turn.page()["progress"] == ["Reading what you wrote", "Reading what you have added"]


def test_what_was_said_before_is_read_again_in_the_next_turn():
    turn = Turn(in_order(hand_in("Yes, until 4 May 2027."), hand_in("They follow the event.")))
    turn.run()
    turn.turn = turn.write("And the costs?")["turn"]
    turn.claim()
    turn.run()
    assert turn.model.given[1]["material"][:3] == ["The advocate [M1]:\nCan my client still sue?", "You [M2]:\nYes, until 4 May 2027.",
                                                  "The advocate [M3]:\nAnd the costs?"]


@pytest.mark.parametrize("misfit, said", [
    ("Yes, until 4 May 2027.", "it is not JSON"), ('{"reply": "Yes.", "form": "poem", "name": null}', "form: it is not one of"),
    ('{"reply": " ", "form": "draft", "name": null}', "reply: it is empty"), ("[]", "it is not a record of fields")])
def test_a_hand_in_that_does_not_fit_goes_back_once(misfit, said):
    turn = Turn(in_order(misfit, hand_in("Yes.")))
    assert turn.run()["saved"] == "yes" and said in read(turn.model.given[1])
    turn = Turn(in_order(misfit, misfit))
    with pytest.raises(Failure) as caught:
        turn.run()
    assert caught.value.code == "model.output_did_not_fit" and [one["whose"] for one in turn.page()["entries"]] == ["message"]


def test_a_crash_at_any_save_ends_in_the_same_reply_with_no_call_made_twice():
    """Every save of the turn is cut off in its turn, before it is made and after it, and the turn is then run again."""
    class Crash(BaseException):
        pass

    def run(cut_at=None, after=False):
        turn = Turn(in_order(hand_in("Yes."), hand_in("No: it was on 4 May.")))
        turn.write("The notice was on 4 May.")  # read by the first round, beside the first message
        saves, real = [], turn.store.__dict__.copy()

        def watched(name):
            def call(**given):
                saves.append(name)
                cut = len(saves) == cut_at
                if cut and not after:
                    raise Crash
                answer = real[name](**given)
                if cut:
                    raise Crash
                return answer
            return call
        for name in ("read_inbox", "save_step", "save_reply"):
            setattr(turn.store, name, watched(name))
        if cut_at is None:
            turn.run()
            return turn, len(saves)
        with pytest.raises(Crash):
            turn.run()
        turn.store.__dict__.update(real)
        if turn.page()["turn"] != "done":
            turn.crashed()
            turn.run()
        return turn, saves[-1]

    whole, number = run()
    wanted = [one["words"] for one in whole.page()["entries"]]
    assert number == 5, "two looks at the inbox, a step started and done, and the reply"
    for cut_at in range(1, number + 1):
        for after in (False, True):
            turn, name = run(cut_at, after)
            made_twice = [step for step, count in turn.model.calls.items() if count > 1]
            if name == "save_step" and not after and cut_at == 3:
                # The call was made and paid for, and the crash came before its answer was saved. No care can save that one.
                assert len(made_twice) == 1
                continue
            assert not made_twice, (name, after)
            assert [one["words"] for one in turn.page()["entries"]] == wanted, (name, after)


def test_a_message_that_came_after_a_crash_is_still_read():
    turn = Turn(in_order(hand_in("Yes."), hand_in("No: it was on 4 May.")))
    save_reply, turn.store.save_reply = turn.store.save_reply, lambda **_: (_ for _ in ()).throw(KeyboardInterrupt)
    with pytest.raises(KeyboardInterrupt):
        turn.run()
    turn.store.save_reply = save_reply
    turn.write("The notice was on 4 May.")
    turn.crashed()
    turn.run()
    assert [one["words"] for one in turn.page()["entries"]][-1] == "No: it was on 4 May."
    assert set(turn.model.calls.values()) == {1}


def test_a_call_that_fails_is_saved_as_failed_and_tried_again_when_the_turn_goes_on():
    turn = Turn(in_order(Failure("gateway.provider_temporary"), hand_in("Yes.")))
    with pytest.raises(Failure) as caught:
        turn.run()
    step = identifiers.step_name(turn.turn, "lead", 1)
    assert caught.value.code == "gateway.provider_temporary"
    assert turn.store.find_step(account=turn.account, turn=turn.turn, step=step)["code"] == "gateway.provider_temporary"
    turn.crashed()
    assert turn.run()["saved"] == "yes" and turn.page()["progress"] == ["Reading what you wrote"], "the line is shown once"


def test_after_stop_nothing_is_shown_and_continue_shows_what_was_paid_for():
    def stopped_meanwhile(call):
        turn.store.stop(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
        return hand_in("Yes.")
    turn = Turn(stopped_meanwhile)
    assert turn.run()["saved"] == "no" and [one["whose"] for one in turn.page()["entries"]] == ["message"]
    getattr(turn.store, "continue_")(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
    turn.claim()
    assert turn.run()["saved"] == "yes" and set(turn.model.calls.values()) == {1}


def test_the_lead_is_told_nothing_of_how_nm_runs_it():
    turn = Turn(in_order(hand_in("Yes.")))
    turn.run()
    given = read(turn.model.given[0]) + turn.model.given[0]["instructions"]
    assert turn.turn not in given and turn.account not in given and turn.matter not in given
