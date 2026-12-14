"""The lead and its moves (Revamped build plan R4.2; D496, D497; 9 Dec 2026), offline with a scripted model.

The scripted model checks each proposal against the moves offered and the conversation so far exactly as the model adapter does
(require_tool_request, require_tool_calls), so every scripted move is a valid move of the approved list."""
import json
from datetime import date

import pytest

from nm.engine import instructions as words
from nm.engine.lead import (
    MOST_MOVES,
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


def entry(dispute="new", heading="Rent arrears", **change):
    return {"dispute": dispute, "heading": heading, "question": "Is the rent due?", "worked_with": [], "confirmed": False,
            "state": "not yet researched", "why_no_findings": "Not yet researched.", "requirements": [], "strong": "",
            "weak": "", "other_side": [], "what_will_decide_it": "", "to_get": [], **change}


def question():
    return {"question": "When was the notice served?", "why": "Time runs from it.", "choices": [], "would_assume": ""}


def read_back(*entries):
    return "read_back", {"understood": ["A monthly lease of a shop [M1]."], "questions": [], "case_file": list(entries)}


def findings(dispute="X1", then="wait"):
    return "dispute_findings", {"dispute": dispute, "law_and_facts": "Notice is needed [P1].", "strong_and_weak": "Strong.",
                                "other_side": "None.", "time_limits": [], "need_from_you": [], "next": "The full advice.",
                                "then": then, "case_file": [entry(dispute, state="findings shown", why_no_findings="")]}


def search(*asked, case_file=()):
    return "send_search_agents", {"questions": [{"dispute": d, "question": q} for d, q in asked], "case_file": list(case_file)}


def advice(*disputes):
    return "full_advice", {"understood": ["A lease."], "first_thing": "Serve notice.", "need_from_you": [], "case_file": [],
                           "disputes": [{"dispute": d, "to_do": "Serve notice.", "have_ready": "The lease.", "advice": "Go.",
                                         "could_go_wrong": "Little.", "next_steps": [], "time_limits": []} for d in disputes]}


class Scripted:
    """A model that proposes the scripted moves in turn, checked as the adapter checks them; an exception is raised instead."""

    def __init__(self, *steps):
        self.steps, self.seen = list(steps), []

    def tool_call(self, prompt, tools, tier, *, messages=(), max_tokens=None):
        require_tool_request(tools, messages)
        self.seen.append({"prompt": prompt, "tools": [tool.name for tool in tools], "messages": messages})
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        number = len(self.seen)
        # A provider's call identities are its own and never repeat, a continued turn's included.
        calls = tuple(ToolCall(f"c{len(messages)}.{number}.{n}", name, arguments) for n, (name, arguments) in enumerate(step, 1))
        require_tool_calls(calls, tools, messages)
        return ToolCallResult(None, calls, tier, "scripted", "gpt-6-luna",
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


def lead(model, work=None, **given):
    saved = []
    given.setdefault("library", Library())
    given.setdefault("checked", False)  # code's checks (R5) have their own tests
    done = run(model, MATTER, work or Work(), today=TODAY, save=lambda w: saved.append(w.to_json()), **given)
    return done, saved


def test_the_lead_reads_back_first_and_nm_waits_with_each_new_dispute_labelled():
    model = Scripted([read_back(entry(), entry(heading="Subletting"))])
    work, saved = lead(model, reader=Reader())
    first = model.seen[0]
    assert first["prompt"].system == words.SHARED and first["prompt"].cache_through == len(MATTER.text) + 2
    assert first["prompt"].user.endswith(words.LEAD + "\n\n" + words.TODAY.format(today="2026-12-09"))
    assert first["tools"] == [*[name for name in words.LEAD_MOVES if name != "send_opposing_counsel"], "provision"]
    assert work.waiting and list(work.case_file) == ["X1", "X2"] and work.case_file["X2"]["heading"] == "Subletting"
    assert work.spoken[0]["kind"] == "read_back"
    assert work.spoken[0]["data"]["case_file"][0]["dispute"] == "X1"
    assert work.spoken[0]["written"] == work.spoken[0]["data"], "nothing held back: as written is as released (D515 (2))"
    assert work.messages[-1].text == words.SHOWN + "\n" + words.LABELLED.format(labels="X1 = Rent arrears; X2 = Subletting")
    assert len(saved) == 1 and work.calls[0]["agent"] == "lead" and work.calls[0]["cached"] == 600


def test_search_agents_hand_back_and_the_lead_reads_the_held_words_they_were_shown_never_theirs():
    asked = []
    held = "[P1] The Test Act, 1900, s.5\nA monthly tenancy ends on fifteen days' notice."
    call = {"agent": "search_agent", "model": "gpt-6-luna", "failed": None}

    def agent(**given):
        asked.append(given)
        return Handback((("P1", "It sets the notice.", held),), "No judgment on shops.", "The second page of judgments.",
                        ("P9",), (call,), dropped_paragraphs=(("J4", "40"),))

    model = Scripted([search(("X1", "What notice ends a monthly tenancy?"))], [findings()])
    work, saved = lead(model, Work(case_file={"X1": entry("X1")}), reader=Reader(), search=agent, others=(HAND_BACK,))
    receipt = work.messages[1].text
    assert [(each["dispute"], each["heading"], each["question"]) for each in asked] == [
        ("X1", "Rent arrears", "What notice ends a monthly tenancy?")]
    assert [tool.name for tool in asked[0]["offered"]] == model.seen[0]["tools"], "the agent is offered the lead's one list"
    assert receipt == "\n".join([words.AGENT_FOUND.format(question="What notice ends a monthly tenancy?"), held,
                                 words.WHY_IT_MATTERS.format(why="It sets the notice."),
                                 words.NOT_FOUND.format(not_found="No judgment on shops."),
                                 words.NOT_READ.format(not_read="The second page of judgments.")])
    assert work.dropped == [{"dispute": "X1", "label": "P9"}, {"dispute": "X1", "label": "J4", "paragraph": "40"}]
    assert {**call, "move": "c0.1.1", "sent": 1, "dispute": "X1", "question": "What notice ends a monthly tenancy?"} in work.calls, (
        "the agent's call joins the lead's account, naming the agent (D514)")
    second = model.seen[1]["messages"]
    assert second[0].carried == (json.dumps({"type": "reasoning", "encrypted_content": "r1"}),)
    assert work.waiting and work.spoken[0]["kind"] == "dispute_findings" and len(saved) == 2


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


def test_a_dispute_added_in_the_same_move_can_be_searched_by_its_heading():
    asked = []
    model = Scripted([search(("Subletting", "Is subletting a breach?"), case_file=[entry(heading="Subletting")])],
                     [findings("X2")])
    work, _ = lead(model, Work(case_file={"X1": entry("X1")}), search=lambda **given: asked.append(given["dispute"]) or Handback())
    assert asked == ["X2"] and "X2 = Subletting" in work.messages[1].text


def test_findings_that_go_on_keep_the_lead_working_and_the_full_advice_ends_it():
    model = Scripted([findings("X1", then="go on")], [findings("X2", then="go on")], [advice("X1", "X2")])
    work, saved = lead(model, Work(case_file={"X1": entry("X1"), "X2": entry("X2", heading="Subletting")}))
    assert [spoken["kind"] for spoken in work.spoken] == ["dispute_findings", "dispute_findings", "full_advice"]
    assert work.waiting and len(saved) == 3 and work.since_spoke == 0


def test_questions_that_wait_end_the_turn():
    model = Scripted([("ask_questions", {"questions": [question()], "then": "wait", "case_file": []})])
    work, _ = lead(model)
    assert work.waiting and work.spoken[0]["data"]["questions"][0]["why"] == "Time runs from it."


def test_at_the_bound_the_lead_is_told_and_offered_only_the_speaking_moves():
    reads = [[("provision", {"act": "Test Act", "number": str(n)})] for n in range(MOST_MOVES - 1)]
    model = Scripted(*reads, [("short_answer", {"passages": [{"label": "P1", "says": "It sets the notice."}],
                                                "case_file": []})])
    reader = Reader()
    work, _ = lead(model, reader=reader)
    assert len(reader.asked) == MOST_MOVES - 1
    assert all("provision" in seen["tools"] for seen in model.seen[:-1])
    assert model.seen[-1]["tools"] == [name for name in words.LEAD_MOVES if name in
                                       ("read_back", "dispute_findings", "ask_questions", "short_answer", "full_advice")]
    assert model.seen[-1]["messages"][-1].text == words.BOUND_REACHED.format(count=MOST_MOVES - 1)
    assert work.waiting and not work.bound_reached and work.since_spoke == 0


@pytest.mark.parametrize("move", [findings("X7"), search(("X7", "A question.")), advice("X1", "X7"),
                                  read_back(entry("X7"))])
def test_a_move_naming_a_dispute_the_case_file_does_not_hold_is_not_carried_out(move):
    model = Scripted([move], [findings()])
    work, _ = lead(model, Work(case_file={"X1": entry("X1")}), search=lambda **given: Handback())
    assert work.messages[1].text.startswith(words.CASE_FILE_NOW) and '"dispute": "X1"' in work.messages[1].text
    assert [spoken["kind"] for spoken in work.spoken] == ["dispute_findings"] and "X7" not in work.case_file


def test_another_roles_move_is_refused_and_the_lead_told_so():
    hand_back = ToolDefinition("hand_back", "A search agent's hand-back.", {
        "type": "object", "additionalProperties": False, "required": ["labels"],
        "properties": {"labels": {"type": "array", "items": {"type": "string"}}}})
    model = Scripted([("hand_back", {"labels": ["P1"]})], [read_back(entry())])
    work, _ = lead(model, others=(hand_back,))
    assert model.seen[0]["tools"][-1] == "hand_back"
    assert work.messages[1].text == words.NOT_YOUR_MOVE and work.waiting


def test_opposing_counsel_is_offered_only_when_switched_on_and_its_case_comes_back_under_the_dispute():
    model = Scripted([("send_opposing_counsel", {"dispute": "X1", "case_file": []})], [findings()])
    sent = []

    def counsel(**given):
        sent.append(given)
        return OtherSidesCase(((f"{given['dispute']} is time-barred.", (), (("M1", "The advocate says rent is unpaid."),)),))

    work, _ = lead(model, Work(case_file={"X1": entry("X1")}), opposing=counsel)
    assert "send_opposing_counsel" in model.seen[0]["tools"]
    assert sent[0]["entry"] == entry("X1") and sent[0]["heading"] == "Rent arrears" and sent[0]["law"] == []
    assert work.messages[1].text == "\n".join([words.OTHER_SIDES_CASE.format(dispute="Rent arrears"),
                                               words.THEIR_POINT.format(point="X1 is time-barred."),
                                               words.UNDERCUTS.format(place="M1", why="The advocate says rent is unpaid.")])
    assert not work.kept_moves


def test_several_moves_in_one_proposal_are_carried_out_in_order_each_with_its_result():
    reader = Reader()
    model = Scripted([("provision", {"act": "Test Act", "number": "5"}), ("provision", {"act": "Test Act", "number": "6"})],
                     [read_back(entry())])
    work, _ = lead(model, reader=reader)
    assert [number for _, number in ((n, a["number"]) for n, a in reader.asked)] == ["5", "6"]
    assert [message.role for message in work.messages[:3]] == ["assistant", "tool", "tool"]


def test_a_message_sent_while_nm_works_reaches_the_lead_at_its_next_move_under_the_next_label():
    arriving = [[], ["The tenant paid half yesterday."]]
    model = Scripted([("provision", {"act": "Test Act", "number": "5"})], [read_back(entry())])
    work, _ = lead(model, reader=Reader(), arriving=lambda: arriving.pop(0))
    assert work.arrived == [{"label": "M2", "text": "The tenant paid half yesterday."}]
    assert model.seen[1]["messages"][-1].text == (f"{words.WROTE_WHILE_WORKING}\n[M2] {words.ADVOCATE}:\n"
                                                  "The tenant paid half yesterday.")


@pytest.mark.parametrize("corrected", ["X1", "new"])
def test_a_label_shown_only_in_a_message_that_was_sent_back_is_still_the_disputes_label(corrected):
    # D524: in a real run the review named X1 from the draft it was given; the lead's corrected read-back used X1 and was
    # thrown away unsaid, because nothing of the unshown draft had stayed.
    found = [Review(faults=({"words": "", "fault": "Something is missing from X1.", "sources": []},)), Review()]
    model = Scripted([read_back(entry())], [read_back(entry(corrected))])
    work, _ = lead(model, review=lambda **given: found.pop(0))
    assert work.waiting and list(work.case_file) == ["X1"] and [s["kind"] for s in work.spoken] == ["read_back"]
    assert work.spoken[0]["data"]["case_file"][0]["dispute"] == "X1", "the same dispute keeps its label"
    assert work.given == {"X1": "Rent arrears"} and Work.from_json(work.to_json()).given == work.given


def test_a_label_code_never_gave_is_still_not_carried_out():
    model = Scripted([read_back(entry("X4"))], [read_back(entry())])
    work, _ = lead(model)
    assert list(work.case_file) == ["X1"] and words.CASE_FILE_NOW in work.messages[1].text


def test_out_of_shape_is_asked_once_more_and_then_the_turn_pauses_with_its_work():
    model = Scripted(SchemaViolation("bad"), [read_back(entry())])
    work, _ = lead(model)
    assert work.waiting and [call["failed"] for call in work.calls] == ["SchemaViolation", None]
    # D523: a failed call keeps which check failed, with what caused it; an answered one says nothing of the kind.
    assert work.calls[0]["why"] == "bad" and "why" not in work.calls[1]
    caused = SchemaViolation("Tool arguments were not valid JSON")
    caused.__cause__ = ValueError("Expecting ',' delimiter: line 1 column 9")
    work, _ = lead(Scripted(caused, [read_back(entry())]))
    assert work.calls[0]["why"] == "Tool arguments were not valid JSON | Expecting ',' delimiter: line 1 column 9"
    model = Scripted(OutputTruncated("cut"), OutputTruncated("cut"))
    with pytest.raises(Paused) as paused:
        lead(model)
    assert paused.value.why == "cut_off" and len(paused.value.work.calls) == 2


def test_any_other_failure_pauses_at_once_and_stop_pauses_before_a_call():
    with pytest.raises(Paused) as paused:
        lead(Scripted(ProviderUnavailable("down")))
    assert paused.value.why == "model_failed" and len(paused.value.work.calls) == 1
    model = Scripted([read_back(entry())])
    with pytest.raises(Paused) as paused:
        lead(model, stopping=lambda: True)
    assert paused.value.why == "stopped" and not model.seen


def test_the_held_law_out_of_reach_pauses_before_any_model_call():
    model = Scripted([read_back(entry())])
    with pytest.raises(Paused) as paused:
        lead(model, library=Library(down=True))
    assert paused.value.why == "law_unreachable" and not model.seen


def test_a_paused_turn_continues_from_its_saved_work_with_the_same_opening():
    model = Scripted([("provision", {"act": "Test Act", "number": "5"})], ProviderUnavailable("down"))
    with pytest.raises(Paused) as paused:
        lead(model, Work(case_file={"X1": entry("X1")}), reader=Reader())
    kept = Work.from_json(paused.value.work.to_json())
    assert kept == paused.value.work
    again = Scripted([findings()])
    work, _ = lead(again, kept, reader=Reader())
    assert again.seen[0]["prompt"] == model.seen[0]["prompt"]
    assert again.seen[0]["messages"][:2] == model.seen[1]["messages"][:2] and work.waiting


def test_the_case_file_as_the_turn_began_is_part_of_the_opening():
    model = Scripted([findings()])
    lead(model, Work(case_file={"X1": entry("X1")}))
    user = model.seen[0]["prompt"].user
    assert words.CASE_FILE_NOW in user and user.index(words.LEAD) < user.index(words.CASE_FILE_NOW)


def test_the_one_list_keeps_its_order_for_every_agent():
    first = offered(reader=Reader(), opposing_on=True)
    assert [tool.name for tool in first] == [*words.LEAD_MOVES, "provision"]
    assert [tool.name for tool in offered(reader=Reader(), opposing_on=True)] == [tool.name for tool in first]


def test_the_lead_is_called_at_the_turns_model_tier():
    model = Scripted([read_back(entry())])
    lead(model, tier=Tier.ROUTINE, effort="medium")
    assert model.seen[0]["prompt"].effort == "medium"


# ---------------------------------------------------------------------------------------------------------------- R4.15 (D514)


def spent(agent, cost, failed=None):
    return {"agent": agent, "model": "gpt-6-luna", "failed": failed, "tokens_in": 100, "cached": 40, "written": 10,
            "tokens_out": 5, "reasoning": 2, "cost_usd": cost, "retries": 0, "ms": 300}


def test_each_agents_calls_name_which_agent_it_was_and_its_figures_are_worked_from_them():
    def agent(*, question, **asked):
        return Handback(calls=(spent("search_agent", 0.001), spent("search_agent", 0.002, failed="SchemaViolation"))
                        if question == "Q one?" else (spent("search_agent", 0.004),))

    model = Scripted([search(("X1", "Q one?"), ("X1", "Q two?")), ("send_opposing_counsel", {"dispute": "X1", "case_file": []})],
                     [findings()])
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
                     ("reviewer", "c3.2.1", None, None, None, "dispute_findings", 0, 1, 0, 0.005)]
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

    model = Scripted([findings()])
    with pytest.raises(Paused) as paused:
        lead(model, Work(case_file={"X1": entry("X1")}), review=review)
    kept = Work.from_json(paused.value.work.to_json())
    done, _ = lead(model, kept, review=review)
    reviewer = [row for row in accounts(done.calls)["agents"] if row["agent"] == "reviewer"]
    assert asked == [None, "{}"] and len(reviewer) == 1
    assert (reviewer[0]["move"], reviewer[0]["kind"], reviewer[0]["calls"], reviewer[0]["failed"], reviewer[0]["cost_usd"]) == (
        "c0.1.1", "dispute_findings", 2, 1, 0.003)


# ---------------------------------------------------------------------------------------------------------------- R4.5 (D516)


def test_once_nm_waits_nothing_more_of_the_proposal_is_carried_out_no_read_search_or_counsel():
    sent, reader = [], Reader()

    def agent(**asked):
        sent.append(asked)
        return Handback()

    model = Scripted([("send_opposing_counsel", {"dispute": "X1", "case_file": []}), read_back(entry("X1")),
                      search(("X1", "What notice?")), ("provision", {"act": "The Test Act, 1900", "number": "5"})])
    work, _ = lead(model, Work(case_file={"X1": entry("X1")}), reader=reader, search=agent,
                   opposing=lambda **asked: sent.append(asked) or OtherSidesCase())
    assert work.waiting and work.spoken[0]["kind"] == "read_back" and sent == [] and reader.asked == []
    results = {message.call_id: message.text for message in work.messages if message.role == "tool"}
    assert results == {"c0.1.1": words.AFTER_WAITING, "c0.1.2": words.SHOWN, "c0.1.3": words.AFTER_WAITING,
                       "c0.1.4": words.AFTER_WAITING}, "each move left answered, the conversation whole"
    assert work.kept_moves == {} and [call["agent"] for call in work.calls] == ["lead"]


def test_a_message_sent_back_or_going_on_does_not_stop_the_rest_of_its_proposal():
    rounds, found = [], []

    def review(**asked):
        rounds.append(asked["kind"])
        return Review(faults=({"words": "", "fault": "Part payment is not addressed.", "sources": []},)
                      if len(rounds) == 1 else ())

    def agent(*, question, **asked):
        found.append(question)
        return Handback()

    model = Scripted([findings(), search(("X1", "Sent back?"))], [findings(then="go on"), search(("X1", "Going on?"))],
                     [advice("X1")])
    work, _ = lead(model, Work(case_file={"X1": entry("X1")}), search=agent, review=review)
    assert found == ["Sent back?", "Going on?"] and rounds == ["dispute_findings", "dispute_findings", "full_advice"]
    assert [spoken["kind"] for spoken in work.spoken] == ["dispute_findings", "full_advice"] and work.waiting
    assert words.AFTER_WAITING not in [message.text for message in work.messages]


def test_continued_after_a_pause_in_the_waiting_messages_review_the_rest_is_still_not_carried_out():
    asked, sent = [], []

    def review(*, work=None, **given):
        asked.append(work)
        if work is None:
            raise Paused("model_failed", type("Kept", (), {"calls": [], "to_json": lambda self: "{}"})())
        return Review()

    model = Scripted([read_back(entry("X1")), search(("X1", "What notice?"))])
    with pytest.raises(Paused) as paused:
        lead(model, Work(case_file={"X1": entry("X1")}), review=review, search=lambda **given: sent.append(given))
    kept = Work.from_json(paused.value.work.to_json())
    done, _ = lead(model, kept, review=review, search=lambda **given: sent.append(given))
    assert asked == [None, "{}"] and sent == [] and done.waiting and len(model.seen) == 1
    assert [message.text for message in done.messages if message.role == "tool"] == [words.SHOWN, words.AFTER_WAITING]


# ---------------------------------------------------------------------------------------------------------------- R4.7 (D517)


def test_an_answer_given_in_the_window_reaches_the_lead_tied_to_its_question_and_is_saved_with_it():
    given = [[{"question": "When was the notice served?", "text": "On 1 March."}, "Also, he paid half."]]
    work, saved = lead(Scripted([findings()]), Work(case_file={"X1": entry("X1")}),
                       arriving=lambda: given.pop() if given else [])
    assert [message.text for message in work.messages[:2]] == [
        "\n".join([words.ANSWERED_WHILE_WORKING.format(question="When was the notice served?"), f"[M2] {words.ADVOCATE}:",
                   "On 1 March."]),
        "\n".join([words.WROTE_WHILE_WORKING, f"[M3] {words.ADVOCATE}:", "Also, he paid half."])]
    assert Work.from_json(saved[-1]).arrived == [
        {"label": "M2", "text": "On 1 March.", "question": "When was the notice served?"},
        {"label": "M3", "text": "Also, he paid half."}]


# ---------------------------------------------------------------------------------------------------------------- R4.8 (D518)


def arrives(*polls):
    """The advocate's messages as code takes them, one list for each time code looks, then none."""
    left = [list(each) for each in polls]
    return lambda: left.pop(0) if left else []


def test_a_correction_sent_mid_work_reaches_the_lead_at_its_next_move_and_the_earlier_message_stays_as_shown():
    correction = "The notice was served on 3 March, not 1 March."
    reviewed = []

    def review(**asked):
        reviewed.append((asked["kind"], [each["label"] for each in asked["arrived"]]))
        return Review()

    redone = findings(then="go on")
    redone[1]["law_and_facts"] = "Notice is needed [P1]; served on 3 March [M2], not 1 March as first said."
    model = Scripted([findings(then="go on")], [redone], [advice("X1")])
    work, saved = lead(model, Work(case_file={"X1": entry("X1")}), review=review, arriving=arrives([], [correction]))
    first_shown = Work.from_json(saved[0]).spoken[0]
    told = [message.text for message in model.seen[1]["messages"] if message.role == "user"]
    assert told == ["\n".join([words.WROTE_WHILE_WORKING, f"[M2] {words.ADVOCATE}:", correction])]
    assert [spoken["kind"] for spoken in work.spoken] == ["dispute_findings", "dispute_findings", "full_advice"]
    assert work.spoken[0] == first_shown, "the earlier message stays exactly as it was shown (D473 (4))"
    assert reviewed == [("dispute_findings", []), ("dispute_findings", ["M2"]), ("full_advice", ["M2"])]
    assert work.arrived == [{"label": "M2", "text": correction}] and work.waiting


def test_a_message_that_arrives_while_the_full_advice_is_checked_sends_it_back_before_it_is_shown():
    late = "Also, the tenant paid half the rent in March."
    reviewed = []

    def review(**asked):
        reviewed.append(asked["kind"])
        return Review()

    model = Scripted([advice("X1")], [advice("X1")])
    work, saved = lead(model, Work(case_file={"X1": entry("X1")}), review=review, arriving=arrives([], [late]))
    assert [(message.role, message.text) for message in work.messages if message.role != "assistant"] == [
        ("tool", words.ADVICE_AFTER_ARRIVAL),
        ("user", "\n".join([words.WROTE_WHILE_WORKING, f"[M2] {words.ADVOCATE}:", late])),
        ("tool", words.SHOWN)]
    assert Work.from_json(saved[0]).spoken == [] and len(work.spoken) == 1, "nothing of the first advice stays"
    assert Work.from_json(saved[0]).corrections == 0, "nothing was found wrong: not one of the two corrections (D518 (2))"
    assert reviewed == ["full_advice", "full_advice"] and work.corrections == 0 and work.unread == []
    assert work.arrived == [{"label": "M2", "text": late}] and work.waiting


def test_a_message_taken_while_the_advice_was_checked_is_kept_through_a_pause_and_read_once_on_continue():
    late = "Also, the tenant paid half the rent in March."

    class AgentWork:
        calls = []

        def to_json(self):
            return "{}"

    def agent(*, work=None, **given):
        if work is None:
            raise Paused("law_unreachable", AgentWork())
        return Handback()

    model = Scripted([advice("X1"), search(("X1", "Part payment?"))], [advice("X1")])
    with pytest.raises(Paused) as paused:
        lead(model, Work(case_file={"X1": entry("X1")}), search=agent, arriving=arrives([], [late]))
    kept = Work.from_json(paused.value.work.to_json())
    assert kept.unread == [{"label": "M2", "text": late}] and kept.spoken == []
    done, _ = lead(model, kept, search=agent, arriving=arrives())
    told = [message.text for message in model.seen[1]["messages"] if message.role == "user"]
    assert told == ["\n".join([words.WROTE_WHILE_WORKING, f"[M2] {words.ADVOCATE}:", late])]
    assert done.unread == [] and done.arrived == [{"label": "M2", "text": late}] and len(done.spoken) == 1
