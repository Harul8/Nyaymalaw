"""CR-06 (the owner's word, 23 December 2026; docs/nm_flow_agreed.md, C1 to C8). The lead is told of what code is certain of, the independent reader of
what code doubts and of what it found earlier, and the advocate, below a reply that is shown whole, of what is still wrong. With scripted models, and
the mistakes that code must catch planted in what they hand in."""
import functools
import json
from types import SimpleNamespace

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.checks import Checks
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from tests import test_s2_invariants
from tests.engine.test_lead import Turn
from tests.test_cr_page import LINED, TINTED, _nothing_to_press_on, _parts, _served_live
from tests.test_s11_review import OPEN, SEARCH, _board, _engine, decision
from tests.test_s14_corrections import _engine as _browser_engine
from tests.test_s2_invariants import _screenshot
from tests.test_s21_drafts import proposed, run
from tests.test_s3_invariants import _browser, _type
from tests.test_s35_intake import _exercise

WORDS = "The notice came on 10 December 2026 and gives us fifteen days. Can we still answer it?"


def reader(*answers):
    return Scripted(in_order(*answers), identity="stand-in-review")


def handed(reply, *, form="short answer", **board):
    return json.dumps({"kind": "full work", "form": form, "name": None, "reply": reply, "projection": board or None})


def told(call, begins):
    """The part of what the independent reader was given that begins so, or nothing."""
    return next((one for one in call["material"] if one.startswith(begins)), "")


def last(turn):
    return turn.page()["entries"][-1]


CERTAIN, DOUBTED, EARLIER = "NM's own checks are certain", "NM's own checks could not tell", "NM's own checks found these faults in earlier versions"


# --------------------------------------------------------------------------------------------------------------------- who is told ---


def test_what_code_doubts_goes_to_the_reader_alone():
    """The doubt here was once about words in quotation marks that stood apart from their source. Since 25 December 2026 (CR-40) code asks for the line
    that a source rests on instead, once, and says nothing of the other."""
    cites = json.dumps(json.loads(handed('Write that it "is denied in part", as you ask [M1].')) | {"lines": []})
    turn, checked = Turn(in_order(cites, cites), words=WORDS), reader(decision("neutral"))
    assert run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 2
    assert "You gave no line for [M1]" in turn.model.given[1]["rounds"][0]["then"][0]
    [call] = checked.given
    assert "[M1]" in told(call, DOUBTED) and "gave no line of it" in told(call, DOUBTED) and "is denied in part" not in told(call, DOUBTED)
    assert not told(call, CERTAIN) and not told(call, EARLIER) and "objections" not in last(turn)


def test_the_reader_hears_how_a_calculation_took_the_words_that_leave_a_date_open():
    """C1: "the 10th" is read by the lead, who has the whole matter in view, and the reader sees the words and what the lead took them for side by
    side. Before CR-40 (the owner, 25 December 2026) code read the words itself and doubted those that leave the date open. Now it reads none, and the
    reader is told so of every calculation."""
    ten, fifteen = dict(source="M1", text="on the 10th", date="2026-12-10"), dict(source="M1", text="fifteen days")
    count = asks(("calculate_window", dict(trigger=ten, last=fifteen | {"number": 15, "unit": "day"}, rule=fifteen, include_trigger="no", excluded=[], shift="no", closed=[])))
    turn = Turn(in_order(count, handed("The last day is 25 December 2026 [C1].")), words="It is December. The notice came on the 10th and gives us fifteen days.")
    checked = reader(SEARCH, OPEN, decision("full"))
    assert run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 2
    given = "\n".join(checked.given[0]["material"])
    assert "on the 10th [M1], taken to mean 10 December 2026\\n" in given and "fifteen days [M1], taken to mean 15 days\\n" in given
    assert "is what those words mean: NM compares the words alone, and calculates with what the lead gave" in given and not told(checked.given[0], DOUBTED)


def test_the_reader_hears_of_a_false_source_that_was_dropped_while_its_claim_stayed():
    """Real run of 23 December 2026: the lead invented a message of the advocate's. Told that the label stands for nothing, it dropped the label and
    kept the claim, and code was satisfied. Only the independent reader caught it, by itself."""
    claim = "The builder's name is Naveen, as your later message says{}."
    turn, checked = Turn(in_order(handed(claim.format(" [M3]")), handed(claim.format(""))), words=WORDS), reader(decision("neutral"))
    assert run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 2
    assert "M3 is not a label you have been given" in turn.model.given[1]["rounds"][0]["then"][0]
    [call] = checked.given
    assert "[M3]" in told(call, EARLIER) and "nothing false took its place" in told(call, EARLIER) and not told(call, CERTAIN)
    assert "objections" not in last(turn), "what has gone is no concern of the advocate's"


@pytest.mark.parametrize("opened", [True, False])
def test_the_reader_clears_what_code_was_certain_of_only_by_showing_where_it_is(opened):
    """C6. The lead names a passage that was never put before anyone in this matter."""
    cites = 'A notice "must be in writing" [P1].'
    turn, checked = Turn(in_order(*[handed(cites)] * 3), words=WORDS), reader(*([SEARCH] if opened else []), decision("neutral"))
    assert run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 3 and turn.reply() == cites
    assert "[P1]" in told(checked.given[0], CERTAIN) and "unless you show where the source or the words are" in told(checked.given[0], CERTAIN)
    if opened:
        assert "objections" not in last(turn)
    else:
        assert last(turn)["objections"] == {"points": [], "checks": [
            {"about": cites, "wrong": "The source that NM named for this is not among what it was given or has read."}]}


def test_a_turn_run_again_goes_the_way_it_went_though_the_reader_has_opened_the_source_since():
    """What code found in each hand-in is kept. Looked for afresh, the first one would now pass, and be read and paid for besides the second."""
    turn = Turn(in_order(handed('A notice "must be in writing" [P1].'), handed("A notice must be in writing.")), words=WORDS)
    checked = reader(SEARCH, decision("neutral"))
    recorded, turn.store.record_review = turn.store.record_review, lambda **_: (_ for _ in ()).throw(KeyboardInterrupt)
    with pytest.raises(KeyboardInterrupt):
        run(turn, checked)
    turn.store.record_review = recorded
    turn.crashed()
    assert run(turn, checked)["entry"] == "M2" and turn.reply() == "A notice must be in writing."
    assert set(turn.model.calls.values()) == set(checked.calls.values()) == {1} and (len(turn.model.calls), len(checked.calls)) == (2, 2)


# ----------------------------------------------------------------------------------------------------------------- planted mistakes ---


#: Each is planted in work that is otherwise right, and stays: what is said of it below the reply, and beside which of its words.
PLANTED = [
    ("It came on 10 December [M1]. The contract allows it [D7.2].", "The contract allows it [D7.2].", "is not among what it was given or has read"),
    ("It came on 10 December [M1]. The Act says so [P41, section 9].", "The Act says so [P41, section 9].", "is not among what it was given or has read"),
    ("It came on 10 December [M1]. The deed allows it [D9].", "The deed allows it [D9].", "is not among what it was given or has read"),
    ('It came on 10 December [M1]. It "gives us fifty days" [M1].', '"gives us fifty days"', "They are not written there"),
    ("Your words were:\n\n> The notice came on 11 December 2026\n\n[M1]", "The notice came on 11 December 2026", "They are not written there"),
]


@pytest.mark.parametrize("reply, about, wrong", PLANTED)
def test_a_planted_mistake_is_caught_and_told_below_the_reply(reply, about, wrong):
    turn, checked = Turn(in_order(*[handed(reply)] * 3), words=WORDS), reader(decision("neutral"))
    assert run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 3, "the lead is asked to put it right, twice"
    assert turn.reply() == reply and _board(turn)["state"] == "current", "nothing is cut out, and the matter opens"
    [left] = last(turn)["objections"]["checks"]
    assert left["about"] == about and wrong in left["wrong"]


COUNTED = {"start": {"text": "10 December 2026", "source": "M1", "date": "2026-12-10"},
           "period": {"text": "fifteen days", "source": "M1", "number": 15, "unit": "day"}, "purpose": "Answer the notice"}


@pytest.mark.parametrize("day, counted", [("2026-12-25", None), ("2026-12-26", "2026-12-25")])
def test_a_last_day_that_the_count_does_not_come_to_is_marked_beside_the_date(day, counted):
    """C8: a wrong last day is not left to a note below."""
    given = handed("Answer it before the time runs out [M1].", last_days=[COUNTED | {"day": day}])
    turn, checked = Turn(in_order(*[given] * 3), words=WORDS), reader(decision("neutral"))
    assert run(turn, checked)["entry"] == "M2" and len(turn.model.given) == (3 if counted else 1)
    [shown] = _board(turn)["last_days"]
    assert (shown["day"], shown.get("counted")) == (day, counted)
    if counted:
        [left] = last(turn)["objections"]["checks"]
        assert left["about"] == "Last day 26 December 2026: Answer the notice" and "NM's own count gives 25 December 2026: fifteen days counted from 10 December 2026" in left["wrong"]


@pytest.mark.parametrize("changed, wrong", [
    ({"start": COUNTED["start"] | {"source": "D4.1"}}, "The source that NM named for the date that it counts from is not among what it was given or has read."),
    ({"period": COUNTED["period"] | {"source": "P9"}}, "The source that NM named for its period is not among what it was given or has read."),
    ({"day": "2027-01-24", "period": {"text": "forty five days", "source": "M1", "number": 45, "unit": "day"}}, "\u201cforty five days\u201d, are in nothing that NM was given or has read.")])
def test_a_last_day_that_rests_on_nothing_nm_has_is_marked_beside_the_date_too(changed, wrong):
    """C4 and C8: the count comes out, but what is counted from is not there. A true last day beside it has no mark."""
    given = handed("Answer it before the time runs out [M1].", last_days=[COUNTED | {"day": "2026-12-25", "purpose": "Send the money"}, COUNTED | {"day": "2026-12-25"} | changed])
    turn, checked = Turn(in_order(*[given] * 3), words=WORDS), reader(decision("neutral"))
    assert run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 3
    assert {one["purpose"]: (one.get("unconfirmed"), one.get("counted")) for one in _board(turn)["last_days"]} == {"Send the money": (None, None),
                                                                                                                  "Answer the notice": (True, None)}
    [left] = last(turn)["objections"]["checks"]
    assert left["about"].endswith("2026: Answer the notice") or left["about"].endswith("2027: Answer the notice")
    assert left["wrong"].endswith(wrong)


@pytest.mark.parametrize("read_by_model", [True, False])
def test_words_that_a_scan_does_not_have_are_a_doubt_and_of_a_typed_paper_a_fault(read_by_model):
    """C4: NM can have misread the page. Real run of 23 December 2026: "18 December" was right, and NM's first reading had "13 December"."""
    page = {"points_to": "the advocate's paper 1, page 1", "words": "Received on 13 December 2026.", **({"read_by_model": True} if read_by_model else {})}
    store = SimpleNamespace(resolve=lambda **_: dict(page), where_written=lambda *, texts, **_: {"found": [[] for _ in texts], "runs_over": [False for _ in texts]})
    found = Checks(store).check(account=identifiers.new("user"), matter=identifiers.new("matter"), words='It was "Received on 18 December 2026" [D1.1].')
    assert [len(found["faults"]), len(found["doubts"])] == ([0, 1] if read_by_model else [1, 0])
    assert "can itself be wrong there" in found["doubts"][0]["wrong"] if read_by_model else found["faults"][0]["told"]


# ------------------------------------------------------------------------------------------------------- what else can still be wrong ---


def test_a_board_that_is_still_refused_stays_as_it_was_and_the_advocate_is_told_below_the_reply():
    """Before CR-06 a sentence of code's own was put into the reply, and into a draft's private notes."""
    given = handed("Answer it by 25 December 2026 [M1].", resolutions=[{"question": "M1", "answer": "M1"}], next="Send the answer [M1].")
    turn, checked = Turn(in_order(*[given] * 3), words=WORDS), reader(decision("neutral"))
    assert run(turn, checked)["entry"] == "M2" and turn.reply() == "Answer it by 25 December 2026 [M1]."
    assert last(turn)["objections"]["checks"] == [{"about": "The matter board", "wrong": "NM could not confirm what this reply would have changed there, so "
                                                                                       "the board stays as it was."}]
    assert not _board(turn).get("situation")


def test_what_may_never_be_shown_is_still_taken_out_and_nothing_of_that_reply_goes_out():
    """CR-06 leaves this as it was: a request for a secret is no question of whether a point is right."""
    given = handed("Answer it by 25 December 2026 [M1]. Please share the one-time password sent to your phone.", outward={"mode": "same"})
    turn, checked = Turn(in_order(*[given] * 3), words=WORDS), reader(decision("neutral"))
    assert run(turn, checked)["entry"] == "M2"
    assert turn.reply() == "Answer it by 25 December 2026 [M1]. [withheld: NM cannot request that information]"
    assert last(turn)["export_state"] == "held"
    turn = Turn(in_order(*[proposed("## Reply\nPlease share the one-time password sent to your phone.")] * 3), words=WORDS)
    with pytest.raises(Failure):
        run(turn, reader())
    assert [one["whose"] for one in turn.page()["entries"]] == ["message"], "a draft that asks for one is not shown at all"


def test_the_store_itself_hands_out_no_draft_with_a_certain_fault_until_the_advocate_has_read_it():
    """C8: the page offers no copy and no download then, and the store refuses one that is asked for all the same."""
    draft = proposed("## Reply to the notice\nTo the landlord\nWe deny the claim.\nDate: [TO CONFIRM]", document="Reply", audience="Landlord",
                     notes='The notice itself says "the claim is withdrawn" [M1].')
    turn = Turn(in_order(*[draft] * 3), words=WORDS + " Draft a reply.")
    assert run(turn, reader(SEARCH, OPEN, decision("full")))["entry"] == "M2"
    scope, browser = dict(account=turn.account, matter=turn.matter), "a" * 64
    with pytest.raises(Failure) as held:
        turn.store.export_source(**scope, entry="M2")
    assert held.value.kind == "ObjectionsOpen"
    view = turn.store.view_open(**scope, browser=browser, operation=identifiers.new("request"))["view"]
    turn.store.acknowledge_objections(**scope, browser=browser, view=view, entry="M2", request=identifiers.new("request"))
    given = turn.store.export_source(**scope, entry="M2")["text"]
    assert "We deny the claim." in given and "the claim is withdrawn" not in given, "the private notes are never in what goes out"


# ------------------------------------------------------------------------------------------------------------------- on the page ---


def _red(page, where):
    """Whether every word there has the colour of a fault."""
    return page.locator(where).evaluate("""list => { const like = document.createElement("i"); like.style.color = "var(--red)"; list.after(like);
        const wanted = getComputedStyle(like).color; like.remove();
        return [list, ...list.querySelectorAll("*")].every(one => getComputedStyle(one).color === wanted); }""")


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_the_note_stands_below_the_whole_reply_and_the_mark_beside_the_last_day(tmp_path, monkeypatch, width, height):
    reply = 'Answer it in time [M1]. The notice says **"no answer is needed"** [M1]. That is settled law [P9].'
    given = handed(reply, last_days=[COUNTED | {"day": "2026-12-26"}])
    with _exercise(tmp_path) as case:
        runner = Runner(case.store, _browser_engine(case.store, Scripted(in_order(*[given] * 3)), reader(decision("neutral"))), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            _type(page, WORDS)
            expect(page.locator(".yours .words")).to_have_count(1)
            runner.next_work().do()
            for opened_again in (False, True):
                if opened_again:
                    page.reload()
                expect(page.locator("#entry-2 .reply")).to_have_text(
                    'Answer it in time (your message). The notice says "no answer is needed" (your message). That is settled law.')
                assert _parts(page, 2) == ["whose", "reply", "added", "objections"]
                note = page.locator("#entry-2 .checks")
                expect(note.locator(".objections-heading")).to_have_text("NM's own checks could not confirm these points. Check them before you rely on them:")
                expect(note.locator("li")).to_have_text([
                    '"no answer is needed". These words are given as a quotation from your message. They are not written there, nor in anything else that NM '
                    "was given or has read.",
                    "That is settled law. The source that NM named for this is not among what it was given or has read.",
                    "Last day 26 December 2026: Answer the notice. NM's own count gives 25 December 2026: fifteen days counted from 10 December 2026, that day "
                    "itself left out (10 December 2026 + 15 days)."])
                assert _red(page, "#entry-2 .checks ul") and "[P9]" not in page.locator("body").inner_text()
                _nothing_to_press_on(page)
            if width > 1000:
                day = page.locator(".board-last-days li")
                expect(day).to_contain_text("26 December 2026 NM's own count gives 25 December 2026. Check this date before you rely on it. · Answer the notice")
                assert _red(page, ".last-day-doubted")
            assert page.evaluate(TINTED) == [] and page.evaluate(LINED) == [] and not errors
            _screenshot(page, f"CR06-note-{width}")
            context.close()


@pytest.mark.browser
def test_a_draft_with_a_certain_fault_is_neither_copied_nor_downloaded_until_it_is_read(tmp_path, monkeypatch):
    with _exercise(tmp_path) as case:
        draft = proposed("## Reply to the notice\nTo the landlord\nWe deny the claim.\nDate: [TO CONFIRM]", document="Reply", audience="Landlord",
                         notes='The notice itself says "the claim is withdrawn" [M1].')
        runner = Runner(case.store, _browser_engine(case.store, Scripted(in_order(*[draft] * 3)), reader(SEARCH, OPEN, decision("full"))), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            _type(page, WORDS + " Draft a reply.")
            expect(page.locator(".yours .words")).to_have_count(1)
            runner.next_work().do()
            for opened_again in (False, True):
                if opened_again:
                    page.reload()
                expect(page.locator("#entry-2 .reply")).to_contain_text("We deny the claim.")
                expect(page.locator("#entry-2 .checks li")).to_contain_text('"the claim is withdrawn". These words are given as a quotation from your message.')
                assert _parts(page, 2) == ["whose", "reply", "objections", "export-controls"]
                assert "held-copy" in page.locator("#entry-2 .reply").get_attribute("class")
                _nothing_to_press_on(page)
            _screenshot(page, "CR06-draft-held")
            page.get_by_role("button", name="I have read the red points").click()
            for opened_again in (False, True):
                if opened_again:
                    page.reload()
                _nothing_to_press_on(page, but=1)
                assert "held-copy" not in page.locator("#entry-2 .reply").get_attribute("class")
                expect(page.locator("#entry-2 .checks li")).to_contain_text("the claim is withdrawn")
            _screenshot(page, "CR06-draft-read")
            assert not errors
            context.close()
