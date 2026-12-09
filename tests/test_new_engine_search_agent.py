"""A search agent (Revamped build plan R4.3; D498, D499; 9 Dec 2026), offline with a scripted model and a stand-in library.

The scripted model checks each proposal against the moves offered exactly as the model adapter does, so every scripted move is a
valid move of the approved list; the stand-in library answers with invented law in the library's own result shapes."""
import json
from dataclasses import replace

import pytest

from nm.engine import instructions as words
from nm.engine import lead as lead_engine
from nm.engine import search_agent
from nm.engine.lead import Paused, Work, offered
from nm.engine.library import LawUnavailable, Piece, Result, Shown, Treatment
from nm.engine.library_tools import LibraryTools, merge, show
from nm.engine.search_agent import MOST_MOVES, MOST_READING, AgentWork
from nm.shared.model_port import OutputTruncated, Tier
from tests.test_new_engine_lead import MATTER, TODAY, Scripted, entry, findings, read_back, search


def piece(text, place="", position=1):
    return Piece(position, f"c{position}", text, place)


LATER = Shown("J2", "judgment", "Meera Iyer v State of Example", (piece("We are unable to agree with it.", "31", 31),),
              court="High Court of Example", year="2011", citation="(2011) 4 EXL 77")
P1 = Shown("P1", "provision", "The Example Tenancy Act, 1999", (piece("106. A monthly tenancy ends on notice."),),
           locator="s.106")
J1_PAGE = Shown("J1", "judgment", "Asha Rao v Vikram Das", (piece("A wrong month is no notice.", "12", 12),),
                court="High Court of Example", year="2004", citation="(2004) 3 EXL 210", found_more=1,
                adverse_treatments=(Treatment("overruled", LATER),))
J1_READ = replace(J1_PAGE, pieces=(piece("The tenant was served.", "11", 11), piece("A wrong month is no notice.", "12", 12)),
                  found_more=0)


class Held:
    """A stand-in library: each tool answers with the results it is given, in turn, or raises what it is given."""

    def __init__(self, **answers):
        self.answers = {tool: list(given) for tool, given in answers.items()}

    def __getattr__(self, tool):
        def ask(*args, **kwargs):
            answer = self.answers[tool].pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        return ask


def words_search():
    return [("search_by_words", {"words": "notice month", "phrase": False, "where": "library", "acts": [], "page": 1})]


def read_j1():
    return [("read_judgment", {"label": "J1", "paragraph": "12", "around": 1})]


def hand_back(*passages, not_found="", not_read=""):
    return [("hand_back", {"passages": [{"label": label, "why": why} for label, why in passages], "not_found": not_found,
                           "not_read": not_read})]


def tools_for(library):
    tools = LibraryTools(library)
    return tools, offered(reader=tools, others=search_agent.moves())


def agent(model, library, *, work=None, **given):
    tools, every = tools_for(library)
    saved = []
    handback = search_agent.run(model, MATTER, dispute="X1", heading="Rent arrears", question="What notice ends a tenancy?",
                                tools=tools, offered=every, today=TODAY, work=work, save=lambda w: saved.append(w.to_json()),
                                **given)
    return handback, saved


def test_the_agent_opens_as_the_lead_does_then_its_own_words_today_and_the_question():
    model = Scripted(hand_back())
    agent(model, Held())
    prompt = model.seen[0]["prompt"]
    lead_prompt = lead_engine._prompt(MATTER, Work(), None, TODAY)
    assert prompt.system == lead_prompt.system == words.SHARED and prompt.cache_through == lead_prompt.cache_through
    assert prompt.user[:prompt.cache_through] == lead_prompt.user[:lead_prompt.cache_through]
    assert prompt.user[prompt.cache_through:] == "\n\n".join([
        words.SEARCH_AGENT, words.TODAY.format(today="2026-12-09"),
        words.QUESTION_SENT.format(heading="Rent arrears", question="What notice ends a tenancy?")])
    assert model.seen[0]["tools"] == [*[name for name in words.LEAD_MOVES if name != "send_opposing_counsel"],
                                      *words.LIBRARY_TOOLS, "hand_back"]


def test_it_searches_reads_and_hands_back_the_held_words_it_was_shown_never_its_own():
    library = Held(words=[Result("words", shown=(P1, J1_PAGE))], judgment=[Result("judgment", shown=(J1_READ,))])
    model = Scripted(words_search(), read_j1(), hand_back(("J1", "It says a wrong month voids the notice."), ("P1", "The rule."),
                                                          not_found="No Supreme Court judgment."))
    handback, saved = agent(model, library)
    assert [label for label, _, _ in handback.passages] == ["J1", "P1"]
    label, why, held = handback.passages[0]
    assert why == "It says a wrong month voids the notice."
    assert held == show(merge(merge(None, J1_PAGE), J1_READ))
    assert "The tenant was served." in held and words.TREATMENT.format(verb="overruled") in held
    assert words.FOUND_MORE.split("{")[0] not in held, "what one page said of a judgment stays with that page"
    assert handback.not_found == "No Supreme Court judgment." and handback.dropped == ()
    assert [call["agent"] for call in handback.calls] == ["search_agent"] * 3 and len(saved) == 3
    assert model.seen[1]["messages"][0].carried == (json.dumps({"type": "reasoning", "encrypted_content": "r1"}),)
    assert model.seen[1]["messages"][1].text.startswith(words.FROM_ACTS)


def test_a_later_courts_judgment_it_was_shown_may_be_handed_back_too():
    model = Scripted(words_search(), hand_back(("J2", "It overrules J1.")))
    handback, _ = agent(model, Held(words=[Result("words", shown=(J1_PAGE,))]))
    assert handback.passages == (("J2", "It overrules J1.", show(LATER)),)


def test_a_label_never_shown_is_named_back_once_and_then_dropped():
    model = Scripted(words_search(), hand_back(("P1", "The rule."), ("P9", "Invented.")),
                     hand_back(("P1", "The rule."), ("P9", "Invented.")))
    handback, _ = agent(model, Held(words=[Result("words", shown=(P1,))]))
    assert model.seen[2]["messages"][-1].text == words.NOT_SHOWN.format(labels="P9")
    assert [label for label, _, _ in handback.passages] == ["P1"] and handback.dropped == ("P9",)


def test_a_hand_back_corrected_after_it_is_told_drops_nothing():
    model = Scripted(hand_back(("P9", "Invented.")), hand_back(not_found="The library holds nothing on this."))
    handback, _ = agent(model, Held())
    assert handback.passages == () and handback.dropped == () and handback.not_found == "The library holds nothing on this."


def test_at_its_twentieth_move_it_is_told_and_offered_only_its_hand_back():
    searches = [words_search() for _ in range(MOST_MOVES - 1)]
    library = Held(words=[Result("words", shown=(P1,)) for _ in searches])
    model = Scripted(*searches, hand_back(("P1", "The rule."), not_read="The judgments."))
    handback, _ = agent(model, library)
    assert all("search_by_words" in seen["tools"] for seen in model.seen[:-1])
    assert model.seen[-1]["tools"] == ["hand_back"] and model.seen[-1]["messages"][-1].text == words.AGENT_BOUND
    assert handback.not_read == "The judgments."


def test_past_its_reading_bound_it_is_told_and_offered_only_its_hand_back():
    class Reading(Scripted):
        def tool_call(self, prompt, tools, tier, *, messages=(), max_tokens=None):
            result = super().tool_call(prompt, tools, tier, messages=messages, max_tokens=max_tokens)
            read = 2000 + (MOST_READING if len(self.seen) > 1 else 0)
            return replace(result, usage=replace(result.usage, tokens_in=read))

    model = Reading(words_search(), words_search(), hand_back(("P1", "The rule.")))
    agent(model, Held(words=[Result("words", shown=(P1,)), Result("words", shown=(P1,))]))
    assert "search_by_words" in model.seen[1]["tools"] and model.seen[2]["tools"] == ["hand_back"]


def test_a_move_that_is_not_its_own_is_refused_and_it_is_told_so():
    model = Scripted([read_back(entry())], hand_back())
    handback, _ = agent(model, Held())
    assert model.seen[1]["messages"][-1].text == words.NOT_YOUR_MOVE and handback.passages == ()


def test_the_held_law_out_of_reach_pauses_it_with_its_work_kept_and_saved_work_comes_back_whole():
    library = Held(words=[Result("words", shown=(P1, J1_PAGE)), LawUnavailable("down", stores=("judgments",))])
    model = Scripted(words_search(), words_search())
    with pytest.raises(Paused) as paused:
        agent(model, library)
    work = paused.value.work
    assert paused.value.why == "law_unreachable" and set(work.seen) == {"P1", "J1", "J2"} and work.moves == 2
    assert AgentWork.from_json(work.to_json()) == work


def test_cut_off_twice_pauses_it_and_stop_pauses_it_before_a_call():
    with pytest.raises(Paused) as paused:
        agent(Scripted(OutputTruncated("cut"), OutputTruncated("cut")), Held())
    assert paused.value.why == "cut_off" and [call["failed"] for call in paused.value.work.calls] == ["OutputTruncated"] * 2
    model = Scripted(hand_back())
    with pytest.raises(Paused) as paused:
        agent(model, Held(), stopping=lambda: True)
    assert paused.value.why == "stopped" and not model.seen


def test_it_is_offered_the_one_list_with_its_hand_back_or_not_at_all():
    tools = LibraryTools(Held())
    with pytest.raises(ValueError, match="one list"):
        search_agent.run(Scripted(hand_back()), MATTER, dispute="X1", heading="Rent arrears", question="Q?", tools=tools,
                         offered=offered(reader=tools), today=TODAY)


def test_the_lead_sends_an_agent_and_reads_what_it_was_shown_on_one_list_and_one_account():
    library = Held(words=[Result("words", shown=(P1,))])
    tools = LibraryTools(library)
    agent_model = Scripted(words_search(), hand_back(("P1", "The rule.")))

    def send(*, dispute, heading, question, offered):
        return search_agent.run(agent_model, MATTER, dispute=dispute, heading=heading, question=question, tools=tools,
                                offered=offered, today=TODAY, tier=Tier.HARD)

    class Checked:
        def check(self):
            pass

    lead_model = Scripted([search(("X1", "What notice ends a tenancy?"))], [findings()])
    work = lead_engine.run(lead_model, MATTER, Work(case_file={"X1": entry("X1")}), library=Checked(), reader=tools,
                           search=send, others=search_agent.moves(), today=TODAY)
    assert agent_model.seen[0]["tools"] == lead_model.seen[0]["tools"]
    assert show(P1) in work.messages[1].text and words.WHY_IT_MATTERS.format(why="The rule.") in work.messages[1].text
    assert [call["agent"] for call in work.calls] == ["lead", "search_agent", "search_agent", "lead"]
    assert work.waiting
