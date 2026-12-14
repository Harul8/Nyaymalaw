"""The lead and its actions (Revamped build plan R4.2, R4.19, R4.20; D496, D497, D526), offline with a scripted model.

The scripted model checks each proposal against the actions offered and the conversation so far exactly as the model adapter does
(require_tool_request, require_tool_calls), so every scripted action is a valid one of the approved list; a reply is the model's
words."""
import json
from datetime import date

import pytest

from nm.engine import instructions as words
from nm.engine.lead import (
    MOST_STEPS,
    STEPS_PAST,
    Handback,
    OtherSidesCase,
    Paused,
    Review,
    Work,
    accounts,
    offered,
    run,
)
from nm.engine.library import LawUnavailable
from nm.engine.library_tools import Read
from nm.engine.matter import MatterView, Place
from nm.shared.budget_contracts import Completion
from nm.shared.model_port import (
    OutputTruncated,
    ProviderUnavailable,
    SchemaViolation,
    Tier,
    ToolCall,
    ToolCallResult,
    ToolDefinition,
    Usage,
    require_tool_calls,
    require_tool_request,
)

TODAY = date(2026, 12, 9)
HAND_BACK = ToolDefinition("hand_back", words.SEARCH_AGENT_MOVES["hand_back"]["description"],
                           words.SEARCH_AGENT_MOVES["hand_back"]["parameters"])
MATTER = MatterView("## The conversation so far\n[M1] The advocate:\nMy client's tenant has not paid rent.",
                    {"M1": Place("M1", "message", "t1", "My client's tenant has not paid rent.")})
READ = ToolDefinition("provision", "A provision by its Act and number.", {
    "type": "object", "additionalProperties": False, "required": ["act", "number"],
    "properties": {"act": {"type": "string"}, "number": {"type": "string"}}})
READ_SECTION = ("provision", {"act": "Test Act", "number": "5"})


def entry(dispute="new", heading="Rent arrears", **change):
    return {"dispute": dispute, "heading": heading, "question": "Is the rent due?", "worked_with": [],
            "state": "not yet researched", "why_no_findings": "Not yet researched.", "requirements": [], "strong": "",
            "weak": "", "other_side": [], "what_will_decide_it": "", "to_get": [], **change}


def question(text="When was the notice served?", **change):
    return {"question": text, "why": "Time runs from it.", "choices": [], "would_assume": "", **change}


def keep(*entries):
    return "keep_case_file", {"case_file": list(entries)}


def search(*asked, case_file=()):
    return "send_search_agents", {"questions": [{"dispute": d, "question": q} for d, q in asked], "case_file": list(case_file)}


def counsel_on(dispute="X1", case_file=()):
    return "send_opposing_counsel", {"dispute": dispute, "case_file": list(case_file)}


class Scripted:
    """A model that takes the scripted steps in turn, checked as the adapter checks them: words (a reply with no action), a list
    of actions, or words beside actions as a pair; an exception is raised instead."""

    def __init__(self, *steps):
        self.steps, self.seen = list(steps), []

    def tool_call(self, prompt, tools, tier, *, messages=(), max_tokens=None):
        require_tool_request(tools, messages)
        self.seen.append({"prompt": prompt, "tools": [tool.name for tool in tools], "messages": messages})
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        text, actions = (step, []) if isinstance(step, str) else step if isinstance(step, tuple) else (None, step)
        number = len(self.seen)
        # A provider's call identities are its own and never repeat, a continued turn's included.
        calls = tuple(ToolCall(f"c{len(messages)}.{number}.{n}", name, arguments)
                      for n, (name, arguments) in enumerate(actions, 1))
        require_tool_calls(calls, tools, messages)
        return ToolCallResult(text, calls, tier, "scripted", "gpt-6-luna",
                              Usage(1000, 50, 0.0002, 600, {"reasoning_tokens": 20}), 5, completion=Completion.COMPLETE,
                              carried=(json.dumps({"type": "reasoning", "encrypted_content": f"r{number}"}),))


class Library:
    def __init__(self, down=False):
        self.down, self.checked = down, 0

    def check(self):
        self.checked += 1
        if self.down:
            raise LawUnavailable("down", stores=("provision",), tool="check")

    def passages(self):
        return {"P1": {"kind": "provision", "title": "The Test Act, 1900", "locator": "s.5",
                       "pieces": [{"text": "A monthly tenancy ends on fifteen days' notice."}]}}

    def labels(self):
        return [{"label": "P1"}]

    def restore(self, labels):
        self.restored = labels


class Reader:
    definitions = (READ,)

    def __init__(self):
        self.asked = []

    def read(self, name, arguments):
        self.asked.append((name, arguments))
        return Read("[P1] The Test Act, 1900, s.5\nA monthly tenancy ends on fifteen days' notice.")


def lead(model, work=None, *, matter=MATTER, **given):
    saved = []
    given.setdefault("library", Library())
    given.setdefault("checked", False)  # code's checks (R5) have their own tests
    done = run(model, matter, work or Work(), today=TODAY, save=lambda w: saved.append(w.to_json()), **given)
    return done, saved


def told(work):
    """What code told the lead outside an action's result."""
    return [message.text for message in work.messages if message.role == "user"]


def results(work):
    """Each action's result, in order."""
    return [message.text for message in work.messages if message.role == "tool"]


# ---------------------------------------------------------------------------------------------------------- replying (D526)


def test_the_lead_replies_in_words_alone_and_the_turn_ends_with_the_reply_kept_as_written():
    reply = "As I read it, your client is owed rent [M1].\n\nWhen was the last payment?"
    model = Scripted(reply)
    work, saved = lead(model, reader=Reader())
    first = model.seen[0]
    assert first["prompt"].system == words.SHARED and first["prompt"].cache_through == len(MATTER.text) + 2
    assert first["prompt"].reply_allowed
    assert first["prompt"].user.endswith(words.lead_words(counsel=False) + "\n\n" + words.TODAY.format(today="2026-12-09"))
    assert first["tools"] == [*[name for name in words.LEAD_MOVES if name != "send_opposing_counsel"], "provision"]
    assert work.waiting and work.spoken == [{"kind": "reply", "data": {"text": reply}, "written": reply}]
    assert len(model.seen) == 1 and len(saved) == 1 and work.calls[0]["agent"] == "lead" and work.calls[0]["cached"] == 600


def test_words_beside_actions_are_shown_on_the_way_and_the_lead_goes_on():
    model = Scripted(("I am reading the notice provision first.", [READ_SECTION]),
                     "A monthly tenancy ends on fifteen days' notice [P1].")
    reader = Reader()
    work, saved = lead(model, reader=reader)
    assert [spoken["data"]["text"] for spoken in work.spoken] == [
        "I am reading the notice provision first.", "A monthly tenancy ends on fifteen days' notice [P1]."]
    assert work.waiting and len(saved) == 2 and work.since_spoke == 0 and len(reader.asked) == 1
    assert model.seen[1]["messages"][0].text == "I am reading the notice provision first."


def test_several_actions_in_one_proposal_are_carried_out_in_order_each_with_its_result():
    reader = Reader()
    model = Scripted([READ_SECTION, ("provision", {"act": "Test Act", "number": "6"})], "Done.")
    work, _ = lead(model, reader=reader)
    assert [arguments["number"] for _, arguments in reader.asked] == ["5", "6"]
    assert [message.role for message in work.messages] == ["assistant", "tool", "tool", "assistant"]


# ---------------------------------------------------------------------------------------------------------- the case file


def test_the_case_file_is_kept_under_the_labels_code_gives_and_the_lead_is_told_them():
    work, _ = lead(Scripted([keep(entry(), entry(heading="Subletting"))], "Two disputes."))
    assert list(work.case_file) == ["X1", "X2"] and work.case_file["X2"]["heading"] == "Subletting"
    assert work.case_file["X1"]["dispute"] == "X1" and work.given == {"X1": "Rent arrears", "X2": "Subletting"}
    assert results(work) == ["\n".join([words.CASE_FILE_KEPT,
                                        words.LABELLED.format(labels="X1 = Rent arrears; X2 = Subletting")])]


def test_an_entry_that_fails_codes_checks_is_not_kept_and_its_label_stays_the_disputes():
    model = Scripted([keep(entry(strong="Notice was given on 1 March 2024."))], [keep(entry())], "Done.")
    work, _ = lead(model, checked=True)
    refused, accepted = results(work)
    assert refused.startswith("\n".join([words.LABELLED.format(labels="X1 = Rent arrears"), words.CASE_FILE_FAULTS]))
    assert "1 March 2024" in refused
    assert accepted == "\n".join([words.CASE_FILE_KEPT, words.LABELLED.format(labels="X1 = Rent arrears")])
    assert work.case_file["X1"]["strong"] == "" and list(work.case_file) == ["X1"]
    assert [each["kind"] for each in work.checks] == ["case_file", "reply"]


@pytest.mark.parametrize("action", [keep(entry("X7")), search(("X7", "A question.")), counsel_on("X7")])
def test_an_action_naming_a_dispute_the_case_file_does_not_hold_is_not_carried_out(action):
    model = Scripted([action], "Nothing to add.")
    work, _ = lead(model, Work(case_file={"X1": entry("X1")}), search=lambda **given: Handback(),
                   opposing=lambda **given: OtherSidesCase())
    assert results(work)[0].startswith(words.CASE_FILE_NOW) and '"dispute": "X1"' in results(work)[0]
    assert list(work.case_file) == ["X1"] and work.kept_moves == {}


def test_a_dispute_added_in_the_same_action_can_be_searched_by_its_heading():
    asked = []
    model = Scripted([search(("Subletting", "Is subletting a breach?"), case_file=[entry(heading="Subletting")])], "Done.")
    work, _ = lead(model, Work(case_file={"X1": entry("X1")}), search=lambda **given: asked.append(given["dispute"]) or Handback())
    assert asked == ["X2"] and "X2 = Subletting" in results(work)[0]


def test_the_case_file_as_the_turn_began_is_part_of_the_opening():
    model = Scripted("Noted.")
    lead(model, Work(case_file={"X1": entry("X1")}))
    user = model.seen[0]["prompt"].user
    assert words.CASE_FILE_NOW in user and user.index(words.lead_words(counsel=False)) < user.index(words.CASE_FILE_NOW)


# ---------------------------------------------------------------------------------------------- time limits and questions


DATED = MatterView("## The conversation so far\n[M1] The advocate:\nMy client served notice on 1 December 2026.",
                   {"M1": Place("M1", "message", "t1", "My client served notice on 1 December 2026.")})


def working_of(last_day, days_left):
    return {"step": "Serve the reply", "provision": "P1",
            "working": [{"from_date": "2026-12-01", "add": 15, "unit": "days", "to_date": last_day,
                         "why": "From the notice [M1], under [P1]."}],
            "last_day": last_day, "days_left": days_left}


def held_law():
    from nm.engine.library import Result
    from nm.engine.library_tools import LibraryTools
    from tests.test_new_engine_search_agent import P1, Held

    return LibraryTools(Held(provision=[Result("provision", shown=(P1,))]))


READ_P1 = ("read_provision", {"act": "The Example Tenancy Act, 1999", "number": "106"})


def test_a_time_limit_that_comes_out_is_kept_and_its_date_may_be_stated_in_the_reply():
    working = working_of("2026-12-16", 7)
    model = Scripted([READ_P1], [("work_out_time_limit", working)], "Reply by 16 December 2026.")
    work, _ = lead(model, matter=DATED, reader=held_law(), checked=True)
    assert results(work)[1] == words.LIMIT_WORKED.format(step="Serve the reply", last_day="2026-12-16", days_left=7)
    assert work.limits == [working] and work.spoken[0]["data"] == {"text": "Reply by 16 December 2026."}


def test_a_time_limit_that_does_not_come_out_is_named_back_and_its_date_may_not_be_stated():
    model = Scripted([READ_P1], [("work_out_time_limit", working_of("2026-12-15", 6))], "Reply by 15 December 2026.",
                     "Reply within fifteen days of the notice [M1], under [P1].")
    work, _ = lead(model, matter=DATED, reader=held_law(), checked=True)
    assert results(work)[1] == words.CHECK_IN_LIMIT.format(step="Serve the reply", fault=words.STEP_DOES_NOT_COME_OUT.format(
        from_date="2026-12-01", add=15, unit="days", right="2026-12-16", to_date="2026-12-15"))
    assert work.limits == [] and told(work)[0].startswith(words.CHECKS_FOUND) and "15 December 2026" in told(work)[0]
    assert [spoken["data"]["text"] for spoken in work.spoken] == ["Reply within fifteen days of the notice [M1], under [P1]."]


def test_a_question_put_while_the_work_goes_on_reaches_the_advocate_with_the_next_reply():
    model = Scripted([("put_question", question())], "Meanwhile, here is where you stand.")
    work, _ = lead(model)
    assert results(work) == [words.QUESTION_TAKEN]
    assert work.spoken[0]["data"] == {"text": "Meanwhile, here is where you stand.", "need_from_you": [question()]}
    assert work.asked == []


@pytest.mark.parametrize("asked, before, fault", [
    (question("What is your client's net-banking password?"), [], words.QUESTION_UNSAFE),
    (question(), ["When was the notice served?"], words.QUESTION_ASKED_BEFORE),
])
def test_a_question_code_refuses_is_not_put(asked, before, fault):
    model = Scripted([("put_question", asked)], "Here is where you stand.")
    work, _ = lead(model, checked=True, asked_before=before)
    assert results(work) == [words.QUESTION_REFUSED.format(fault=fault)]
    assert work.spoken[0]["data"] == {"text": "Here is where you stand."}


# ---------------------------------------------------------------------------------------------- agents and other roles


def test_search_agents_hand_back_and_the_lead_reads_the_held_words_they_were_shown_never_theirs():
    asked = []
    held = "[P1] The Test Act, 1900, s.5\nA monthly tenancy ends on fifteen days' notice."
    call = {"agent": "search_agent", "model": "gpt-6-luna", "failed": None}

    def agent(**given):
        asked.append(given)
        return Handback((("P1", "It sets the notice.", held),), "No judgment on shops.", "The second page of judgments.",
                        ("P9",), (call,), dropped_paragraphs=(("J4", "40"),))

    model = Scripted([search(("X1", "What notice ends a monthly tenancy?"))], "Fifteen days' notice ends it [P1].")
    work, saved = lead(model, Work(case_file={"X1": entry("X1")}), reader=Reader(), search=agent, others=(HAND_BACK,))
    assert [(each["dispute"], each["heading"], each["question"]) for each in asked] == [
        ("X1", "Rent arrears", "What notice ends a monthly tenancy?")]
    assert [tool.name for tool in asked[0]["offered"]] == model.seen[0]["tools"], "the agent is offered the lead's one list"
    assert results(work)[0] == "\n".join([words.AGENT_FOUND.format(question="What notice ends a monthly tenancy?"), held,
                                          words.WHY_IT_MATTERS.format(why="It sets the notice."),
                                          words.NOT_FOUND.format(not_found="No judgment on shops."),
                                          words.NOT_READ.format(not_read="The second page of judgments.")])
    assert work.dropped == [{"dispute": "X1", "label": "P9"}, {"dispute": "X1", "label": "J4", "paragraph": "40"}]
    assert {**call, "move": "c0.1.1", "sent": 1, "dispute": "X1", "question": "What notice ends a monthly tenancy?"} in work.calls, (
        "the agent's call joins the lead's account, naming the agent (D514)")
    second = model.seen[1]["messages"]
    assert second[0].carried == (json.dumps({"type": "reasoning", "encrypted_content": "r1"}),)
    assert work.waiting and len(saved) == 2


def test_where_one_search_agent_pauses_every_agent_finishes_and_each_ones_work_is_kept():
    class AgentWork:
        calls = [{"agent": "search_agent", "failed": None}]

        def to_json(self):
            return '{"kept": true}'

    def agent(**given):
        if given["question"] == "Second?":
            raise Paused("law_unreachable", AgentWork())
        return Handback((("P1", "It sets the notice.", "[P1] held"),))

    model = Scripted([search(("X1", "First?"), ("X1", "Second?"))])
    with pytest.raises(Paused) as paused:
        lead(model, Work(case_file={"X1": entry("X1")}), search=agent)
    [part] = paused.value.work.kept_moves.values()
    kept = part["agents"]
    assert paused.value.why == "law_unreachable" and [each["question"] for each in kept] == ["First?", "Second?"]
    assert kept[0]["handback"]["passages"] == (("P1", "It sets the notice.", "[P1] held"),)
    assert kept[1] == {"dispute": "X1", "heading": "Rent arrears", "question": "Second?", "paused": "law_unreachable",
                       "work": '{"kept": true}', "counted": 1}
    assert paused.value.work.calls[-1] == {"agent": "search_agent", "failed": None, "move": "c0.1.1", "sent": 2, "dispute": "X1",
                                           "question": "Second?"}, "a paused agent's calls are counted, naming it (D514)"
    assert Work.from_json(paused.value.work.to_json()).kept_moves == json.loads(json.dumps(paused.value.work.kept_moves))


def test_another_roles_action_is_refused_and_the_lead_told_so():
    hand_back = ToolDefinition("hand_back", "A search agent's hand-back.", {
        "type": "object", "additionalProperties": False, "required": ["labels"],
        "properties": {"labels": {"type": "array", "items": {"type": "string"}}}})
    model = Scripted([("hand_back", {"labels": ["P1"]})], "Understood.")
    work, _ = lead(model, others=(hand_back,))
    assert model.seen[0]["tools"][-1] == "hand_back"
    assert results(work) == [words.NOT_YOUR_MOVE] and work.waiting


def test_opposing_counsel_is_offered_and_named_only_when_switched_on_and_its_case_comes_back_under_the_dispute():
    off = Scripted("Noted.")
    lead(off)
    assert "send_opposing_counsel" not in off.seen[0]["tools"] and "Opposing counsel" not in off.seen[0]["prompt"].user
    model = Scripted([counsel_on()], "They will say it is time-barred.")
    sent = []

    def counsel(**given):
        sent.append(given)
        return OtherSidesCase(((f"{given['dispute']} is time-barred.", (), (("M1", "The advocate says rent is unpaid."),)),))

    work, _ = lead(model, Work(case_file={"X1": entry("X1")}), opposing=counsel)
    assert "send_opposing_counsel" in model.seen[0]["tools"]
    assert words.lead_words(counsel=True) in model.seen[0]["prompt"].user
    assert sent[0]["entry"] == entry("X1") and sent[0]["heading"] == "Rent arrears" and sent[0]["law"] == []
    assert results(work)[0] == "\n".join([words.OTHER_SIDES_CASE.format(dispute="Rent arrears"),
                                          words.THEIR_POINT.format(point="X1 is time-barred."),
                                          words.UNDERCUTS.format(place="M1", why="The advocate says rent is unpaid.")])
    assert not work.kept_moves


def test_the_one_list_keeps_its_order_for_every_agent():
    first = offered(reader=Reader(), opposing_on=True)
    assert [tool.name for tool in first] == [*words.LEAD_MOVES, "provision"]
    assert [tool.name for tool in offered(reader=Reader(), opposing_on=True)] == [tool.name for tool in first]


def test_the_lead_is_called_at_the_turns_model_tier():
    model = Scripted("Noted.")
    lead(model, tier=Tier.ROUTINE, effort="medium")
    assert model.seen[0]["prompt"].effort == "medium"


# ---------------------------------------------------------------------------------------------- bounds, failures, pauses


def test_after_many_steps_with_no_reply_the_lead_is_told_once_and_then_the_turn_pauses():
    reads = [[("provision", {"act": "Test Act", "number": str(n)})] for n in range(MOST_STEPS)]
    model = Scripted(*reads, "Here is what I have.")
    work, _ = lead(model, reader=Reader())
    assert told(work) == [words.BOUND_REACHED.format(count=MOST_STEPS)]
    assert model.seen[-1]["tools"] == model.seen[0]["tools"], "nothing is taken away; it is only told"
    assert work.waiting and not work.bound_reached and work.since_spoke == 0
    reads = [[("provision", {"act": "Test Act", "number": str(n)})] for n in range(MOST_STEPS + STEPS_PAST)]
    model = Scripted(*reads)
    with pytest.raises(Paused) as paused:
        lead(model, reader=Reader())
    assert paused.value.why == "out_of_shape" and len(model.seen) == MOST_STEPS + STEPS_PAST


def test_out_of_shape_is_asked_once_more_and_then_the_turn_pauses_with_its_work():
    model = Scripted(SchemaViolation("bad"), "Done.")
    work, _ = lead(model)
    assert work.waiting and [call["failed"] for call in work.calls] == ["SchemaViolation", None]
    # D523: a failed call keeps which check failed, with what caused it; an answered one says nothing of the kind.
    assert work.calls[0]["why"] == "bad" and "why" not in work.calls[1]
    caused = SchemaViolation("Tool arguments were not valid JSON")
    caused.__cause__ = ValueError("Expecting ',' delimiter: line 1 column 9")
    work, _ = lead(Scripted(caused, "Done."))
    assert work.calls[0]["why"] == "Tool arguments were not valid JSON | Expecting ',' delimiter: line 1 column 9"
    model = Scripted(OutputTruncated("cut"), OutputTruncated("cut"))
    with pytest.raises(Paused) as paused:
        lead(model)
    assert paused.value.why == "cut_off" and len(paused.value.work.calls) == 2
    with pytest.raises(Paused) as paused:
        lead(Scripted([], []))  # neither words nor an action
    assert paused.value.why == "out_of_shape"


def test_any_other_failure_pauses_at_once_and_stop_pauses_before_a_call():
    with pytest.raises(Paused) as paused:
        lead(Scripted(ProviderUnavailable("down")))
    assert paused.value.why == "model_failed" and len(paused.value.work.calls) == 1
    model = Scripted("Noted.")
    with pytest.raises(Paused) as paused:
        lead(model, stopping=lambda: True)
    assert paused.value.why == "stopped" and not model.seen


def test_the_held_law_out_of_reach_pauses_before_any_model_call():
    model = Scripted("Noted.")
    with pytest.raises(Paused) as paused:
        lead(model, library=Library(down=True))
    assert paused.value.why == "law_unreachable" and not model.seen


def test_a_paused_turn_continues_from_its_saved_work_with_the_same_opening():
    model = Scripted([READ_SECTION], ProviderUnavailable("down"))
    with pytest.raises(Paused) as paused:
        lead(model, Work(case_file={"X1": entry("X1")}), reader=Reader())
    kept = Work.from_json(paused.value.work.to_json())
    assert kept == paused.value.work
    again = Scripted("Done.")
    work, _ = lead(again, kept, reader=Reader())
    assert again.seen[0]["prompt"] == model.seen[0]["prompt"]
    assert again.seen[0]["messages"][:2] == model.seen[1]["messages"][:2] and work.waiting


def test_work_saved_in_an_earlier_shape_is_read_with_what_this_one_does_not_hold_left_out():
    saved = json.loads(Work(case_file={"X1": entry("X1")}).to_json())
    saved["coverage"] = [{"round": 0}]
    assert Work.from_json(json.dumps(saved)) == Work(case_file={"X1": entry("X1")})


# ---------------------------------------------------------------------------------------------------------------- R4.15 (D514)


def spent(agent, cost, failed=None):
    return {"agent": agent, "model": "gpt-6-luna", "failed": failed, "tokens_in": 100, "cached": 40, "written": 10,
            "tokens_out": 5, "reasoning": 2, "cost_usd": cost, "retries": 0, "ms": 300}


def test_each_agents_calls_name_which_agent_it_was_and_its_figures_are_worked_from_them():
    def agent(*, question, **asked):
        return Handback(calls=(spent("search_agent", 0.001), spent("search_agent", 0.002, failed="SchemaViolation"))
                        if question == "Q one?" else (spent("search_agent", 0.004),))

    model = Scripted([search(("X1", "Q one?"), ("X1", "Q two?")), counsel_on()], "Here it is.")
    work, _ = lead(model, Work(case_file={"X1": entry("X1")}), search=agent,
                   opposing=lambda **asked: OtherSidesCase(calls=(spent("opposing_counsel", 0.003),)),
                   review=lambda **asked: Review(calls=(spent("reviewer", 0.005),)))
    figures = accounts(work.calls)
    which = [(row["agent"], *(row.get(name) for name in ("move", "sent", "dispute", "question", "kind", "round")),
              row["calls"], row["failed"], row["cost_usd"]) for row in figures["agents"]]
    assert which == [("lead", None, None, None, None, None, None, 2, 0, 0.0004),
                     ("search_agent", "c0.1.1", 1, "X1", "Q one?", None, None, 2, 1, 0.003),
                     ("search_agent", "c0.1.1", 2, "X1", "Q two?", None, None, 1, 0, 0.004),
                     ("opposing_counsel", "c0.1.2", None, "X1", None, None, None, 1, 0, 0.003),
                     ("reviewer", "reply1", None, None, None, "reply", 0, 1, 0, 0.005)]
    assert [(row["agent"], row["agents"], row["calls"]) for row in figures["kinds"]] == [
        ("lead", 1, 2), ("search_agent", 2, 3), ("opposing_counsel", 1, 1), ("reviewer", 1, 1)]
    turn = figures["turn"]
    assert (turn["calls"], turn["failed"], turn["cost_usd"], turn["tokens_in"], turn["cached"], turn["written"],
            turn["reasoning"]) == (7, 1, 0.0154, 2500, 1400, 50, 50)
    assert figures["agents"][1]["ms"] == 600 and turn["ms"] >= 1500


def test_records_saved_before_the_names_are_summed_by_kind_and_a_missing_figure_counts_nothing():
    old = [spent("search_agent", 0.001), spent("search_agent", 0.002),
           {"agent": "lead", "failed": "ModelError", "tokens_in": None, "cost_usd": None, "ms": 12}]
    figures = accounts(old)
    assert [(row["agent"], row["calls"], row["failed"], row["cost_usd"], row["tokens_in"]) for row in figures["agents"]] == [
        ("search_agent", 2, 0, 0.003, 200), ("lead", 1, 1, 0.0, 0)]
    assert accounts([spent("lead", 0.1), spent("lead", 0.2)])["turn"]["cost_usd"] == 0.3, "costs summed to the millionth"
    assert accounts([]) == {"agents": [], "kinds": [], "turn": {"calls": 0, "failed": 0, "tokens_in": 0, "cached": 0,
                                                                "written": 0, "tokens_out": 0, "reasoning": 0,
                                                                "cost_usd": 0.0, "ms": 0}}


def test_a_review_paused_and_continued_is_one_agent_its_calls_named_and_joined_once():
    asked = []

    def review(*, work=None, **given):
        asked.append(work)
        if work is None:
            raise Paused("model_failed", type("Kept", (), {"calls": [spent("reviewer", 0.001, failed="ModelError")],
                                                           "to_json": lambda self: "{}"})())
        return Review(calls=(spent("reviewer", 0.001, failed="ModelError"), spent("reviewer", 0.002)))

    model = Scripted("Here it is.")
    with pytest.raises(Paused) as paused:
        lead(model, Work(case_file={"X1": entry("X1")}), review=review)
    kept = Work.from_json(paused.value.work.to_json())
    done, _ = lead(model, kept, review=review)
    reviewer = [row for row in accounts(done.calls)["agents"] if row["agent"] == "reviewer"]
    assert asked == [None, "{}"] and len(reviewer) == 1 and len(model.seen) == 1
    assert (reviewer[0]["move"], reviewer[0]["kind"], reviewer[0]["calls"], reviewer[0]["failed"], reviewer[0]["cost_usd"]) == (
        "reply1", "reply", 2, 1, 0.003)


# ---------------------------------------------------------------------------------------- R4.7, R4.8 (D517, D518): arrivals


def arrives(*polls):
    """The advocate's messages as code takes them, one list for each time code looks, then none."""
    left = [list(each) for each in polls]
    return lambda: left.pop(0) if left else []


def test_an_answer_given_in_the_window_reaches_the_lead_tied_to_its_question_and_is_saved_with_it():
    given = [{"question": "When was the notice served?", "text": "On 1 March."}, "Also, he paid half."]
    work, saved = lead(Scripted("Noted."), arriving=arrives(given))
    assert told(work) == [
        "\n".join([words.ANSWERED_WHILE_WORKING.format(question="When was the notice served?"), f"[M2] {words.ADVOCATE}:",
                   "On 1 March."]),
        "\n".join([words.WROTE_WHILE_WORKING, f"[M3] {words.ADVOCATE}:", "Also, he paid half."])]
    assert Work.from_json(saved[-1]).arrived == [
        {"label": "M2", "text": "On 1 March.", "question": "When was the notice served?"},
        {"label": "M3", "text": "Also, he paid half."}]


def test_a_correction_sent_mid_work_reaches_the_lead_at_its_next_step_and_what_was_shown_stays_as_shown():
    correction = "The notice was served on 3 March, not 1 March."
    reviewed = []

    def review(**asked):
        reviewed.append([each["label"] for each in asked["arrived"]])
        return Review()

    model = Scripted(("Notice is needed [P1].", [READ_SECTION]), "Noted: it was served on 3 March [M2].")
    work, saved = lead(model, reader=Reader(), review=review, arriving=arrives([], [correction]))
    assert told(work) == ["\n".join([words.WROTE_WHILE_WORKING, f"[M2] {words.ADVOCATE}:", correction])]
    assert work.spoken[0] == Work.from_json(saved[0]).spoken[0], "the earlier reply stays exactly as shown (D473 (4))"
    assert reviewed == [[], ["M2"]] and len(work.spoken) == 2
    assert work.arrived == [{"label": "M2", "text": correction}] and work.waiting


def test_a_message_that_arrives_while_the_closing_reply_is_checked_holds_it_back_until_the_lead_has_read_it():
    late = "Also, the tenant paid half the rent in March."
    reviewed = []

    def review(**asked):
        reviewed.append(asked["reply"])
        return Review()

    model = Scripted("The full advice.", "The advice, taking the part payment [M2] into account.")
    work, saved = lead(model, review=review, arriving=arrives([], [late]))
    assert told(work) == [words.REPLY_AFTER_ARRIVAL,
                          "\n".join([words.WROTE_WHILE_WORKING, f"[M2] {words.ADVOCATE}:", late])]
    assert Work.from_json(saved[0]).spoken == [] and len(work.spoken) == 1, "nothing of the first reply stays"
    assert Work.from_json(saved[0]).corrections == 0, "nothing was found wrong: not one of the two corrections (D518 (2))"
    assert reviewed == ["The full advice.", "The advice, taking the part payment [M2] into account."]
    assert work.corrections == 0 and work.unread == [] and work.arrived == [{"label": "M2", "text": late}] and work.waiting


def test_a_message_taken_while_the_reply_was_checked_is_kept_through_a_stop_and_read_once_on_continue():
    late = "Also, the tenant paid half the rent in March."
    stops = iter([False, True])
    model = Scripted("The full advice.", "The advice with the part payment [M2].")
    with pytest.raises(Paused) as paused:
        lead(model, stopping=lambda: next(stops, False), arriving=arrives([], [late]))
    kept = Work.from_json(paused.value.work.to_json())
    assert kept.unread == [{"label": "M2", "text": late}] and kept.spoken == []
    done, _ = lead(model, kept, arriving=arrives())
    assert told(done) == [words.REPLY_AFTER_ARRIVAL,
                          "\n".join([words.WROTE_WHILE_WORKING, f"[M2] {words.ADVOCATE}:", late])]
    assert done.unread == [] and done.arrived == [{"label": "M2", "text": late}] and len(done.spoken) == 1
