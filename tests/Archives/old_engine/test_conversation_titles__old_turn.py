"""Moved from tests/test_conversation_titles.py (plan R1.3, D481-D482, 8 Dec 2026): each titles a conversation through the old turn (its entitle step) or through the operator's run over the conversations saved before (operations/title_conversations.py, archived to nm/Archives/old_engine/tools); old conversations are kept but not shown (D481) and the new engine titles its own (R8).

Archived by retired responsibility; not collected (tests/conftest.py collect_ignore). The kept tests stay in the file
they came from."""
import pytest
from nm.core_engine import titles
from nm.core_engine.conversation import chat_matter_id, title_of
from nm.shared.budget_contracts import Completion
from nm.shared.model_port import ModelResult, ProviderUnavailable, Usage
from tests.test_core_turn import FileMatterStore, ScriptedModel, run


def test_a_conversation_is_titled_once_its_matter_is_understood_and_not_again(store):
    model = ScriptedModel(legal=True)
    asked = []

    def entitle(given):
        asked.append(given)
        return "Reported account matter"
    first = run(store, model, entitle=entitle)
    matter = store.load(chat_matter_id("owner", first["chat_id"]))
    assert title_of(matter) == {"text": "Reported account matter", "from_matter": True}
    assert "matter" in asked[0]
    run(store, model, entitle=entitle, chat_id=first["chat_id"], turn_id="t2", message="And the next step?")
    assert len(asked) == 1, "a title written from the matter is not written again"
    assert title_of(store.load(matter.id))["text"] == "Reported account matter"


def test_once_nm_names_a_conversation_it_stays_as_named(store):
    """D84 (owner, 5 Nov 2026: "once NM names it, let it stay that way"): never written again, whatever the later messages bring."""
    titles_given = iter(["Greeting", "Reported account matter"])
    first = run(store, ScriptedModel(legal=False), entitle=lambda given: next(titles_given))
    matter_id = chat_matter_id("owner", first["chat_id"])
    assert title_of(store.load(matter_id)) == {"text": "Greeting", "from_matter": False}
    run(store, ScriptedModel(legal=True), entitle=lambda given: next(titles_given), chat_id=first["chat_id"], turn_id="t2",
        message="The account was reported.")
    assert title_of(store.load(matter_id)) == {"text": "Greeting", "from_matter": False}


def test_no_title_leaves_the_answer_as_it_was(store):
    def entitle(given):
        raise ProviderUnavailable("Synthetic outage")
    response = run(store, ScriptedModel(legal=True), entitle=entitle)
    assert response["committed"] == "committed"
    assert title_of(store.load(chat_matter_id("owner", response["chat_id"]))) is None


def test_the_operator_titles_the_conversations_saved_before_and_leaves_a_titled_one_alone(store):
    """D83: the conversations saved before titles were written, titled once, by the operator's run; one with a title keeps it."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("title_conversations",
                                                  Path(__file__).resolve().parents[1] / "operations" / "title_conversations.py")
    command = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(command)
    untitled = run(store, ScriptedModel(legal=True))
    titled = run(store, ScriptedModel(legal=True), turn_id="t9", entitle=lambda given: "Already named")
    asked = []

    def entitle(given):
        asked.append(given)
        return "Reported account matter"
    assert command.title_all(store, "owner", entitle, dry=True)["untitled"] == 1 and not asked
    counts = command.title_all(store, "owner", entitle)
    assert counts == {"untitled": 1, "unreadable": 0, "titled": 1, "no_title_given": 0, "not_saved": 0, "words": [3]}
    assert asked[0]["advocate_messages"] == ["Hello."] and "parties" in asked[0]["matter"]
    assert title_of(store.load(chat_matter_id("owner", untitled["chat_id"])))["text"] == "Reported account matter"
    assert title_of(store.load(chat_matter_id("owner", titled["chat_id"])))["text"] == "Already named"
    assert command.title_all(store, "owner", entitle)["untitled"] == 0, "once named, it stays as named"
    assert command.title_all(store, "someone-else", entitle)["untitled"] == 0
