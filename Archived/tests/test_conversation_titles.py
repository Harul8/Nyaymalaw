"""Each conversation in the history under a short title the model writes (plan AN.43, D81-D82; owner, 5 Nov 2026: "put a small name to
the matters in the list instead of large text", "let the model put a appropriate title based on the matter details ... a crisp and
appropriate title"). Code checks only what is mechanical; the model writes it once the matter is understood, beside the answer.
Offline: scripted models; the names are invented."""
from nm.core_engine import titles
from nm.core_engine.conversation import chat_matter_id, save_title
from nm.shared.budget_contracts import Completion
from nm.shared.model_port import ModelResult, ProviderUnavailable, Usage
from tests.served_application import saved_conversation


class Titler:
    """Gives the titles it is scripted with, one per call, and keeps what each call was given."""

    def __init__(self, *titles_):
        self.titles, self.asked = list(titles_), []

    def context_budget(self, tier):
        return 100_000

    def structured(self, prompt, schema, tier, **kwargs):
        import json
        assert prompt.operation == titles.OPERATION and prompt.effort == "medium"
        self.asked.append(json.loads(prompt.user))
        title = self.titles.pop(0)
        if isinstance(title, Exception):
            raise title
        return ModelResult(None, {"title": title}, tier, "synthetic", "fixture", Usage(1, 1, 0), 0, completion=Completion.COMPLETE)


def test_code_checks_only_what_is_mechanical():
    assert titles.admitted("  Asha Rao v.\nGreenfield Builders  ") == ("Asha Rao v. Greenfield Builders", None)
    assert titles.admitted("one two three four five six seven eight nine ten")[0] is not None
    assert titles.admitted("one two three four five six seven eight nine ten eleven") == (
        None, "the title has 11 words; at most 10 are shown")
    assert titles.admitted("   ")[1] == "the title is empty"
    assert titles.first_words("a b c d e f g h i j k l") == "a b c d e f g h i j…"
    assert titles.first_words("Analyse this") == "Analyse this"


def test_a_title_too_long_is_asked_for_once_more_with_why_and_a_failure_leaves_none():
    given = {"advocate_messages": ["Please see the lease."]}
    model = Titler("The long running dispute between the landlord and the tenant over the shop lease", "Lease dispute over the shop")
    assert titles.entitle(model, given) == "Lease dispute over the shop"
    assert model.asked[1]["why_it_cannot_be_shown"] == "the title has 14 words; at most 10 are shown"
    assert titles.entitle(Titler(ProviderUnavailable("outage")), given) is None
    assert titles.entitle(Titler("x " * 20, "y " * 20), given) is None


def test_the_title_is_written_from_the_advocates_own_messages_and_nothing_else():
    """Plan R1.3: the old engine's understanding of the matter went with it, so the title is written from the advocate's own
    messages alone - never NM's answers or the papers."""
    context = {"conversation": [{"record_role": "original_account", "text": "Earlier message."},
                                {"record_role": "nm_interpretation", "text": "NM's earlier answer."}],
               "latest": {"text": "Latest message."}, "documents": [{"text": "A page of the papers."}]}
    assert titles.material(context) == {"advocate_messages": ["Earlier message.", "Latest message."]}
    assert titles.material({"conversation": [], "latest": {"text": ""}}) == {"advocate_messages": []}


def _titled(served, title="Reported account of the client"):
    """A conversation the new engine made, titled as NM titles one (plan R1.3: no turn writes a title while NM is rebuilt)."""
    chat_id = saved_conversation(served)
    matter = served.store.load(chat_matter_id("core-owner@example.test", chat_id))
    save_title(served.store, matter, {"text": title, "from_matter": True})
    return chat_id


def test_the_history_lists_each_conversation_under_its_title(served):
    _titled(served)
    chat, = served.client.get("/api/work").json()["chats"]
    assert chat["title"] == "Reported account of the client" and chat["preview"] == "Inspect this reported account."


def test_the_conversation_says_its_title_and_a_small_route_gives_it_alone(served):
    """D84: the page shows the title at the conversation's beginning - read with the conversation, or alone after an answer."""
    reply = {"chat_id": _titled(served)}
    assert served.client.get(f"/api/chats/{reply['chat_id']}").json()["title"] == "Reported account of the client"
    assert served.client.get(f"/api/chats/{reply['chat_id']}/title").json() == {
        "chat_id": reply["chat_id"], "title": "Reported account of the client"}
    assert served.client.get("/api/chats/new_nothing/title").status_code == 404
    other = served.login("core-other@example.test")
    assert other.get(f"/api/chats/{reply['chat_id']}/title").status_code == 404
