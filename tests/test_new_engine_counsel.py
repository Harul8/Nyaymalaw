"""Opposing counsel (Revamped build plan R4.4; D466, D502, D503; 9 Dec 2026), offline with a scripted model and a stand-in
library.

Phase 1: counsel alone - how it opens, what it is given, its hand-over and the checks on it, its bound, failures and Continue,
and the switch. Phase 2: counsel sent by the lead - the law before the lead given to it, counsel sent on several disputes side by
side once the proposal's other moves are carried out, a paused counsel taken up on Continue, and what it hands over put before
the lead in held words."""
import json
import threading
from dataclasses import replace

import pytest

from nm.engine import counsel, search_agent
from nm.engine import instructions as words
from nm.engine import lead as lead_engine
from nm.engine.lead import Handback, OtherSidesCase, Paused, Work, offered
from nm.engine.library import LawUnavailable, Result
from nm.engine.library_tools import LibraryTools, merge, show, to_json
from nm.engine.matter import MatterView, Place
from nm.engine.search_agent import MOST_MOVES
from nm.shared.model_port import Tier
from tests.test_new_engine_lead import TODAY, Library, Scripted, entry, findings, search
from tests.test_new_engine_search_agent import J1_PAGE, J1_READ, P1, TWELVE, Held, words_search

MATTER = MatterView("## The conversation so far\n[M1] The advocate:\nMy client's tenant has not paid rent.\n\n## The papers\n"
                    "[D1] lease.pdf, page 1:\nRent is due on the first of each month.",
                    {"M1": Place("M1", "message", "t1", "My client's tenant has not paid rent."),
                     "D1": Place("D1", "page", "t1", "Rent is due on the first of each month.", part="page", name="lease.pdf",
                                 page=1, document_ref="d1")})
OTHERS = (*search_agent.moves(), *counsel.moves())


def hand_over(*points, not_found="", not_read=""):
    """Each point as (point, passages, places): each passage (label, why) or (label, why, paragraphs), each place (label, why)."""
    return [("hand_over_case", {
        "points": [{"point": point,
                    "passages": [{"label": each[0], "paragraphs": list(each[2]) if len(each) > 2 else [], "why": each[1]}
                                 for each in passages],
                    "places": [{"place": place, "why": why} for place, why in places]} for point, passages, places in points],
        "not_found": not_found, "not_read": not_read})]


def tools_for(library):
    tools = LibraryTools(library)
    return tools, offered(reader=tools, opposing_on=True, others=OTHERS)


def argue(model, library=None, *, law=(), work=None, **given):
    tools, every = tools_for(library or Held())
    saved = []
    case = counsel.run(model, MATTER, dispute="X1", heading="Rent arrears", entry=entry("X1"), law=list(law), tools=tools,
                       offered=every, today=TODAY, work=work, save=lambda w: saved.append(w.to_json()), **given)
    return case, saved


# ---------------------------------------------------------------------------------------------------------------- phase 1


def test_counsel_opens_as_every_agent_does_then_its_words_today_the_dispute_and_the_law_before_the_lead():
    model = Scripted(hand_over())
    argue(model, law=[P1])
    prompt = model.seen[0]["prompt"]
    lead_prompt = lead_engine._prompt(MATTER, Work(), None, TODAY)
    assert prompt.system == lead_prompt.system == words.SHARED and prompt.cache_through == lead_prompt.cache_through
    assert prompt.user[:prompt.cache_through] == lead_prompt.user[:lead_prompt.cache_through]
    assert prompt.user[prompt.cache_through:] == "\n\n".join([
        words.OPPOSING_COUNSEL, words.TODAY.format(today="2026-12-09"),
        words.DISPUTE_SENT.format(heading="Rent arrears", entry=json.dumps(entry("X1"), ensure_ascii=False, indent=1)),
        words.LAW_BEFORE_LEAD.format(passages=show(P1))])
    assert model.seen[0]["tools"] == [*words.LEAD_MOVES, *words.LIBRARY_TOOLS, "hand_back", "hand_over_case"]
    assert prompt.operation == "engine.opposing_counsel"


def test_with_no_law_before_the_lead_counsel_is_told_so():
    model = Scripted(hand_over())
    argue(model)
    assert model.seen[0]["prompt"].user.endswith(words.NO_LAW_YET)


def test_counsel_cites_the_law_it_was_given_and_what_it_found_itself_in_held_words_with_the_advocates_own_pages():
    library = Held(words=[Result("words", shown=(J1_PAGE,))], judgment=[Result("judgment", shown=(TWELVE,))])
    model = Scripted(words_search(), hand_over(
        ("The notice named the wrong month.", [("J1", "A wrong month is no notice.", ["12"]), ("P1", "Notice is needed.")],
         [("D1", "The lease fixes the first of the month.")]),
        ("The tenant was never in arrears.", [], [("M1", "Only the advocate's word.")]),
        not_found="No later judgment against them."))
    case, saved = argue(model, library, law=[P1])
    (first, passages, places), (second, none, undercut) = case.points
    assert first == "The notice named the wrong month." and [label for label, _, _ in passages] == ["J1", "P1"]
    assert passages[0][2] == show(replace(merge(None, J1_PAGE), pieces=TWELVE.pieces)) and passages[1][2] == show(P1)
    assert places == (("D1", "The lease fixes the first of the month."),) and none == ()
    assert undercut == (("M1", "Only the advocate's word."),)
    assert case.not_found == "No later judgment against them." and case.dropped == case.dropped_places == ()
    assert [json.loads(shown)["label"] for shown in case.shown] == ["J1", "P1"]
    assert [call["agent"] for call in case.calls] == ["opposing_counsel", "opposing_counsel"]
    assert len(saved) == 2


def test_labels_paragraphs_and_places_never_shown_or_not_held_are_named_back_together_once_then_dropped():
    point = ("The notice was late.", [("J1", "The rule.", ["12", "40"]), ("P9", "Invented.")],
             [("D1", "The lease."), ("D9", "No such page.")])
    model = Scripted(words_search(), hand_over(point), hand_over(point))
    case, _ = argue(model, Held(words=[Result("words", shown=(J1_PAGE,))], judgment=[Result("judgment", shown=(TWELVE,))]))
    assert model.seen[2]["messages"][-1].text == "\n".join([
        words.NOT_SHOWN.format(labels="P9"), words.PARAGRAPHS_NOT_SHOWN.format(paragraphs="[J1] 40"),
        words.PLACES_NOT_HELD.format(places="D9")])
    ((_, passages, places),) = case.points
    assert [label for label, _, _ in passages] == ["J1"] and places == (("D1", "The lease."),)
    assert case.dropped == ("P9",) and case.dropped_paragraphs == (("J1", "40"),) and case.dropped_places == ("D9",)


def test_a_hand_over_corrected_after_it_is_told_drops_nothing_and_none_is_a_hand_over_too():
    model = Scripted(hand_over(("A point.", [], [("D7", "No such page.")])), hand_over(("A point.", [], [("D1", "The lease.")])))
    case, _ = argue(model)
    assert case.points == (("A point.", (), (("D1", "The lease."),)),) and case.dropped_places == ()
    case, _ = argue(Scripted(hand_over()))
    assert case.points == () and case.dropped == ()


def test_at_its_twentieth_move_counsel_is_told_in_its_own_words_and_offered_only_its_hand_over():
    library = Held(words=[Result("words", shown=(P1,))] * (MOST_MOVES - 1))
    model = Scripted(*[words_search()] * (MOST_MOVES - 1), hand_over())
    argue(model, library)
    assert model.seen[-1]["tools"] == ["hand_over_case"]
    assert model.seen[-1]["messages"][-1].text == words.COUNSEL_BOUND


def test_another_roles_move_is_refused_and_counsel_told_so():
    model = Scripted([("hand_back", {"passages": [], "not_found": "", "not_read": ""})], hand_over())
    argue(model)
    assert model.seen[1]["messages"][-1].text == words.NOT_YOUR_MOVE


def test_the_law_out_of_reach_pauses_counsel_and_continue_goes_on_exactly_as_it_began():
    library = Held(words=[LawUnavailable("down", stores=("judgments",)), Result("words", shown=(J1_PAGE,))])
    model = Scripted(words_search(), hand_over(("A point.", [("J1", "The rule.")], [])))
    with pytest.raises(Paused) as paused:
        argue(model, library, law=[P1])
    assert paused.value.why == "law_unreachable" and "P1" in paused.value.work.seen
    case, _ = argue(model, library, law=[], work=paused.value.work.to_json())
    assert len(model.seen) == 2 and model.seen[1]["prompt"] == model.seen[0]["prompt"], "no call repeated; the same opening"
    assert [label for label, _, _ in case.points[0][1]] == ["J1"]


def test_stop_pauses_counsel_before_a_call():
    model = Scripted(hand_over())
    with pytest.raises(Paused) as paused:
        argue(model, stopping=lambda: True)
    assert paused.value.why == "stopped" and not model.seen


def test_counsel_must_be_offered_the_one_list_with_its_own_move():
    tools = LibraryTools(Held())
    with pytest.raises(ValueError, match="one list"):
        counsel.run(Scripted(hand_over()), MATTER, dispute="X1", heading="Rent arrears", entry=entry("X1"), law=[],
                    tools=tools, offered=offered(reader=tools, others=search_agent.moves()), today=TODAY)


@pytest.mark.parametrize("setting, on", [("on", True), (" ON ", True), ("off", False), ("", False), (None, False)])
def test_the_switch_is_a_server_setting_and_off_unless_it_says_on(setting, on):
    assert counsel.switched_on({} if setting is None else {counsel.SWITCH: setting}) is on


# ---------------------------------------------------------------------------------------------------------------- phase 2


def lead(model, work, **given):
    saved = []
    given.setdefault("library", Library())
    done = lead_engine.run(model, MATTER, work, today=TODAY, others=OTHERS, save=lambda w: saved.append(w.to_json()),
                           checked=False, **given)
    return done, saved


def test_the_lead_sends_counsel_which_is_given_the_law_the_lead_read_and_the_case_comes_back_in_held_words():
    tools = LibraryTools(Held(provision=[Result("provision", shown=(P1,))]))
    counsel_model = Scripted(hand_over(("Notice was needed and not given.", [("P1", "It needs notice.")],
                                        [("D1", "The lease fixes the date.")])))

    def send(*, dispute, heading, entry, law, offered, work=None):
        return counsel.run(counsel_model, MATTER, dispute=dispute, heading=heading, entry=entry, law=law, tools=tools,
                           offered=offered, today=TODAY, tier=Tier.HARD, work=work)

    lead_model = Scripted([("read_provision", {"act": "The Example Tenancy Act, 1999", "number": "106"})],
                          [("send_opposing_counsel", {"dispute": "X1", "case_file": []})], [findings()])
    work, _ = lead(lead_model, Work(case_file={"X1": entry("X1")}), reader=tools, opposing=send)
    assert counsel_model.seen[0]["tools"] == lead_model.seen[0]["tools"], "one list for every agent"
    assert counsel_model.seen[0]["prompt"].user.endswith(words.LAW_BEFORE_LEAD.format(passages=show(P1)))
    assert work.messages[3].text == "\n".join([
        words.OTHER_SIDES_CASE.format(dispute="Rent arrears"), words.THEIR_POINT.format(point="Notice was needed and not given."),
        show(P1), words.HELPS_THEM.format(why="It needs notice."),
        words.UNDERCUTS.format(place="D1", why="The lease fixes the date.")])
    assert [call["agent"] for call in work.calls] == ["lead", "lead", "opposing_counsel", "lead"]
    assert list(work.before_lead) == ["P1"] and work.kept_moves == {} and work.waiting


def test_counsel_works_after_the_proposals_other_moves_given_the_case_file_and_law_they_left():
    given = []

    def send(**asked):
        given.append(asked)
        return OtherSidesCase()

    def agent(**asked):
        return Handback((("P1", "The rule.", show(P1)),), shown=(to_json(merge(None, P1)),))

    model = Scripted([("send_opposing_counsel", {"dispute": "X1", "case_file": []}),
                      search(("X1", "What notice?"), case_file=[entry("X1", weak="The notice may be late.")])], [findings()])
    work, _ = lead(model, Work(case_file={"X1": entry("X1")}), search=agent, opposing=send)
    assert given[0]["entry"]["weak"] == "The notice may be late." and [item.label for item in given[0]["law"]] == ["P1"]
    assert [message.call_id for message in work.messages[1:3]] == ["c0.1.2", "c0.1.1"], "counsel's result comes last"
    assert work.messages[2].text == "\n".join([words.OTHER_SIDES_CASE.format(dispute="Rent arrears"), words.NO_POINTS])


def test_counsel_sent_on_several_disputes_in_one_proposal_works_side_by_side():
    together = threading.Barrier(2, timeout=5)

    def send(*, dispute, **asked):
        together.wait()
        return OtherSidesCase(((f"{dispute} fails.", (), ()),))

    model = Scripted([("send_opposing_counsel", {"dispute": "X1", "case_file": []}),
                      ("send_opposing_counsel", {"dispute": "X2", "case_file": []})], [findings()])
    work, _ = lead(model, Work(case_file={"X1": entry("X1"), "X2": entry("X2", heading="Subletting")}), opposing=send)
    assert [message.text.splitlines()[:2] for message in work.messages[1:3]] == [
        [words.OTHER_SIDES_CASE.format(dispute="Rent arrears"), words.THEIR_POINT.format(point="X1 fails.")],
        [words.OTHER_SIDES_CASE.format(dispute="Subletting"), words.THEIR_POINT.format(point="X2 fails.")]]


def test_where_one_counsel_pauses_the_other_finishes_and_continue_takes_up_only_the_paused_one():
    class CounselWork:
        calls = [{"agent": "opposing_counsel", "failed": None}]

        def to_json(self):
            return '{"kept": true}'

    sent = []

    def send(*, dispute, work=None, **asked):
        sent.append((dispute, work))
        if dispute == "X2" and work is None:
            raise Paused("law_unreachable", CounselWork())
        calls = ({"agent": "opposing_counsel", "failed": None},) * (2 if work else 1)
        return OtherSidesCase(((f"{dispute} fails.", (), ()),), dropped_places=("D9",) if dispute == "X2" else (), calls=calls)

    model = Scripted([("send_opposing_counsel", {"dispute": "X1", "case_file": []}),
                      ("send_opposing_counsel", {"dispute": "X2", "case_file": []})], [findings()])
    with pytest.raises(Paused) as paused:
        lead(model, Work(case_file={"X1": entry("X1"), "X2": entry("X2", heading="Subletting")}), opposing=send)
    kept = Work.from_json(paused.value.work.to_json())
    first, second = kept.kept_moves.values()
    assert "case" in first and second["paused"] == "law_unreachable" and second["work"] == '{"kept": true}'
    assert [message.role for message in kept.messages] == ["assistant"], "no result yet: Continue carries both out"
    done, _ = lead(model, kept, opposing=send)
    assert sent == [("X1", None), ("X2", None), ("X2", '{"kept": true}')], "the finished counsel is not run again"
    assert [call["agent"] for call in done.calls].count("opposing_counsel") == 3, "each counsel's calls are counted once"
    assert [message.role for message in done.messages[:3]] == ["assistant", "tool", "tool"] and len(model.seen) == 2
    assert {"dispute": "X2", "place": "D9"} in done.dropped and done.kept_moves == {}


def test_what_counsel_hands_over_joins_the_law_before_the_lead():
    def send(**asked):
        held = show(replace(merge(None, J1_READ), pieces=TWELVE.pieces))
        return OtherSidesCase((("A wrong month.", (("J1", "It voids it.", held),), ()),),
                              shown=(to_json(replace(merge(None, J1_READ), pieces=TWELVE.pieces)),))

    model = Scripted([("send_opposing_counsel", {"dispute": "X1", "case_file": []})], [findings()])
    work, _ = lead(model, Work(case_file={"X1": entry("X1")}), opposing=send)
    # D510 (3): the later court's judgment shown with J1 is put before the lead under its own label too.
    assert sorted(work.before_lead) == ["J1", "J2"] and "A wrong month is no notice." in work.messages[1].text
