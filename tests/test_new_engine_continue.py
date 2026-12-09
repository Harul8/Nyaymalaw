"""Work kept and Continue (Revamped build plan R4.10; D454 (4), (8), D465, D476, D490 (3), D498 (5); 9 Dec 2026), offline.

Phase 1: the library's labels go with the work, so a Continue - in the same process or after a restart - finds every provision
and judgment under the label it was given.
"""
import json

import pytest

from nm.engine.library import Library
from tests.test_new_engine_library import parts  # noqa: F401  (the stand-in library's fixture)


def saved(library):
    """The label table as it is saved with the work and read back."""
    return json.loads(json.dumps(library.labels()))


def test_a_library_given_the_saved_labels_finds_each_passage_under_its_label_and_goes_on_numbering(parts):  # noqa: F811
    first = Library(*parts)
    found = first.words("essence", phrase=True, where="library")
    judgment = next(shown.label for shown in found.shown if shown.kind == "judgment")
    first.judgment(judgment)
    after_restart = Library(*parts)
    after_restart.restore(saved(first))
    assert after_restart.passages() == first.passages()
    assert after_restart.judgment(judgment).shown[0].title == first.judgment(judgment).shown[0].title
    again = after_restart.words("essence", phrase=True, where="library")
    assert [shown.label for shown in again.shown] == [shown.label for shown in found.shown]
    later = [shown.label for shown in after_restart.words("sale", where="acts", acts=["Sale of Widgets Act, 2001"]).shown]
    held = set(first.passages())
    assert later and set(later) - held, "the Act search gives provisions not given before"
    assert all(label in held or int(label[1:]) > sum(other[0] == label[0] for other in held) for label in later), (
        "a new provision is numbered after those given before the restart")


def test_taking_back_the_same_table_changes_nothing_and_a_table_naming_another_identity_is_refused(parts):  # noqa: F811
    first = Library(*parts)
    first.words("essence", phrase=True, where="library")
    table = saved(first)
    second = Library(*parts)
    second.restore(table)
    second.restore(table)
    assert second.labels() == first.labels()
    changed = json.loads(json.dumps(table))
    changed[0]["key"] = [changed[0]["key"][0], "another"]
    with pytest.raises(ValueError, match="names another provision or judgment"):
        second.restore(changed)


# Phase 2: Stop, a failure or a restart pauses the turn with its work saved; Continue goes on from it, carrying out whatever was
# left without a result before any agent is called again, so no model call is repeated and nothing is put in twice.

from nm.engine import instructions as words  # noqa: E402
from nm.engine import search_agent  # noqa: E402
from nm.engine.lead import Paused, Work, run  # noqa: E402
from nm.engine.library import LawUnavailable, Result  # noqa: E402
from nm.engine.library_tools import LibraryTools  # noqa: E402
from nm.shared.model_port import RateLimited, UsageLimitReached  # noqa: E402
from tests.test_new_engine_lead import (  # noqa: E402
    MATTER,
    TODAY,
    Reader,
    Scripted,
    entry,
    findings,
    search,
)
from tests.test_new_engine_search_agent import (  # noqa: E402
    J1_PAGE,
    P1,
    TWELVE,
    Held,
    hand_back,
    tools_for,
    words_search,
)


class Checked:
    """The lead's library where the law is not read by the lead: it opens, and gives no labels of its own."""

    def check(self):
        pass

    def labels(self):
        return []


def lead(model, work, *, library=None, **given):
    """One run of the lead; the work as saved each time, read back as a restart would read it."""
    saved = []
    try:
        run(model, MATTER, work, library=library or Checked(), today=TODAY, save=lambda w: saved.append(w.to_json()),
            checked=False, **given)
    except Paused as paused:
        return paused.why, saved
    return None, saved


def test_stop_pauses_with_the_work_saved_and_continue_goes_on_from_it():
    model = Scripted([findings()])
    flags = iter([True])
    why, saved = lead(model, Work(case_file={"X1": entry("X1")}), stopping=lambda: next(flags, False))
    assert why == "stopped" and len(saved) == 1 and model.seen == []
    why, saved = lead(model, Work.from_json(saved[-1]))
    assert why is None and len(model.seen) == 1 and Work.from_json(saved[-1]).waiting


def test_a_move_left_without_its_result_is_carried_out_on_continue_and_the_lead_is_not_asked_again():
    class Unreachable(Reader):
        def read(self, name, arguments):
            raise LawUnavailable("down", stores=("acts",), tool="provision", asked=arguments)

    model = Scripted([("provision", {"act": "The Test Act, 1900", "number": "5"}), findings()])
    why, saved = lead(model, Work(case_file={"X1": entry("X1")}), reader=Unreachable())
    paused = Work.from_json(saved[-1])
    assert why == "law_unreachable" and len(model.seen) == 1 and [m.role for m in paused.messages] == ["assistant"]
    reader = Reader()
    why, saved = lead(model, paused, reader=reader)
    done = Work.from_json(saved[-1])
    assert why is None and len(model.seen) == 1, "the same request is run again; the lead is not asked again (D490 (3))"
    assert reader.asked == [("provision", {"act": "The Test Act, 1900", "number": "5"})]
    assert [m.role for m in done.messages] == ["assistant", "tool", "tool"] and done.waiting and done.spoken


def test_agents_paused_mid_move_are_taken_up_where_they_stood_and_the_dispute_is_labelled_once():
    first_model = Scripted(words_search(), hand_back(("J1", "The case.")))
    first_library = Held(words=[Result("words", shown=(J1_PAGE,))])
    second_model = Scripted(words_search(), hand_back(("P1", "The rule.")))
    second_library = Held(words=[LawUnavailable("down", stores=("judgments",)), Result("words", shown=(P1,))])
    agents = {"First?": (first_model, LibraryTools(first_library)), "Second?": (second_model, LibraryTools(second_library))}

    def send(*, dispute, heading, question, offered, work=None):
        model, tools = agents[question]
        return search_agent.run(model, MATTER, dispute=dispute, heading=heading, question=question, tools=tools,
                                offered=offered, today=TODAY, work=work)

    lead_model = Scripted([search(("Rent arrears", "First?"), ("Rent arrears", "Second?"), case_file=[entry()])],
                          [findings()])
    given = {"search": send, "others": search_agent.moves(), "reader": LibraryTools(first_library)}
    why, saved = lead(lead_model, Work(), **given)
    paused = Work.from_json(saved[-1])
    assert why == "law_unreachable" and list(paused.case_file) == ["X1"]
    [part] = paused.kept_moves.values()
    assert [("handback" in agent, agent.get("paused")) for agent in part["agents"]] == [
        (True, None), (False, "law_unreachable")]
    why, saved = lead(lead_model, paused, **given)
    done = Work.from_json(saved[-1])
    assert why is None and list(done.case_file) == ["X1"] and done.kept_moves == {}
    receipt = done.messages[1].text
    assert receipt.count(words.LABELLED.format(labels="X1 = Rent arrears")) == 1
    assert words.AGENT_FOUND.format(question="First?") in receipt and words.AGENT_FOUND.format(question="Second?") in receipt
    assert (len(lead_model.seen), len(first_model.seen), len(second_model.seen)) == (2, 2, 2), "no model call repeated"
    assert [call["agent"] for call in done.calls].count("search_agent") == 4, "each agent's calls are counted once"


def test_an_agent_paused_reading_a_paragraph_for_its_hand_back_hands_back_on_continue_without_being_asked_again():
    model = Scripted(words_search(), hand_back(("J1", "The rule.", ["12"])))
    library = Held(words=[Result("words", shown=(J1_PAGE,))],
                   judgment=[LawUnavailable("down", stores=("judgments",)), Result("judgment", shown=(TWELVE,))])
    tools, every = tools_for(library)
    with pytest.raises(Paused) as paused:
        search_agent.run(model, MATTER, dispute="X1", heading="Rent arrears", question="Q?", tools=tools, offered=every,
                         today=TODAY)
    handback = search_agent.run(model, MATTER, dispute="X1", heading="Rent arrears", question="Q?", tools=tools,
                                offered=every, today=TODAY, work=paused.value.work.to_json())
    assert len(model.seen) == 2 and "A wrong month is no notice." in handback.passages[0][2]


@pytest.mark.parametrize("failure, why", [(UsageLimitReached("The allowance is used up."), "allowance"),
                                          (RateLimited("Too many requests."), "service_busy")])
def test_the_allowance_used_up_and_the_service_still_busy_pause_by_their_own_names_and_continue_calls_again(failure, why):
    model = Scripted(failure, [findings()])
    paused_why, saved = lead(model, Work(case_file={"X1": entry("X1")}))
    paused = Work.from_json(saved[-1])
    assert paused_why == why and paused.calls[-1]["failed"] == type(failure).__name__
    assert lead(model, paused)[0] is None and len(model.seen) == 2


def test_after_a_restart_every_passage_keeps_its_label(parts):  # noqa: F811
    first = Library(*parts)
    model = Scripted([("search_by_words", {"words": "essence", "phrase": True, "where": "library", "acts": [], "page": 1})],
                     [findings()])
    flags = iter([False, True])
    why, saved = lead(model, Work(case_file={"X1": entry("X1")}), library=first, reader=LibraryTools(first),
                      stopping=lambda: next(flags, False))
    assert why == "stopped" and Work.from_json(saved[-1]).labels == saved_table(first)
    after_restart = Library(*parts)
    why, saved = lead(model, Work.from_json(saved[-1]), library=after_restart, reader=LibraryTools(after_restart))
    assert why is None and after_restart.passages() == first.passages()


def test_while_nm_waits_nothing_is_held_open_and_the_saved_work_is_the_whole_work():
    model = Scripted([findings()])
    why, saved = lead(model, Work(case_file={"X1": entry("X1")}))
    waiting = Work.from_json(saved[-1])
    assert why is None and waiting.waiting and waiting.proposal is None and waiting.kept_moves == {}
    assert Work.from_json(waiting.to_json()) == waiting


def saved_table(library):
    return json.loads(json.dumps(library.labels()))
