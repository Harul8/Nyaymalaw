"""A new matter in guided intake whose account and plan a test scripts (plan AN.64, D380), through the served application: what the
advocate sends and presses, what each model call was given, and what is saved. Every person, place and paper is invented. The models
are scripted: this proves how NM holds an account, never how well a model reads."""
import json
from copy import deepcopy

from nm.core_engine import message_reader, steps
from nm.core_engine.conversation import chat_matter_id, shown_of, stored_chat
from nm.shared.model_port import Completion, ModelResult, Usage
from tests.read_backs import changes, closely, fact, line, party, problem
from tests.served_application import OWNER
from tests.test_core_answer_sections import Scripted, scripted_answers
from tests.test_core_documents import Checker
from tests.test_core_research import planned, understanding

__all__ = ["ACTING", "ASKED", "CHAT", "DENIED", "DIFFER", "KIRAN", "LATA", "MESSAGE", "Matter", "PAID", "SUBJECT", "UNSTATED",
           "account", "changes", "fact", "given", "line", "party", "problem", "unstated"]

CHAT = stored_chat(OWNER, None, "turn-1")
ACTING = "I act for Kiran"
PAID = "Kiran told me that he paid the deposit on 3 May."
DENIED = "Lata says that no deposit reached her."
ASKED = "What can be recovered?"
SUBJECT = {"identifier": "Unit 4B", "what": "the flat the deposit was for", "words": "Unit 4B"}
MESSAGE = f"{ACTING}. The flat is Unit 4B. {PAID} {DENIED} {ASKED}"
UNSTATED = f"The flat is Unit 4B. {PAID} {DENIED} {ASKED}"
DIFFER = "They differ on whether the deposit was paid."
#: The text code gives the two statements, in every view.
KIRAN = "According to Kiran: he paid the deposit on 3 May."
LATA = "According to Lata: no deposit reached her."


def account(**over):
    """The read-back as its writer first gives it."""
    return {"summary": [line("F1"), line("F1", "F2", comparison=DIFFER)], "asked": [ASKED], "ruled_out": [],
            "parties": [party("Kiran", "F1", acts_for=ACTING), party("Lata", "F2")], "subjects": [SUBJECT],
            "facts": [fact("F1", "Kiran", "he paid the deposit on 3 May", PAID),
                      fact("F2", "Lata", "no deposit reached her", DENIED)], **over}


def unstated():
    """The same where no message says whom the advocate acts for."""
    return account(parties=[party("Kiran", "F1"), party("Lata", "F2")])


def given(text):
    """What the writer was given of the read-back that stands and what was sent since."""
    return json.loads(text.split("has sent since:\n", 1)[1].split("\n\nProposed factual read-back", 1)[0])


class Matter:
    """The served application's matter: `writes` the read-back's writer gives in turn - the first a whole one, each later one what it
    changes, then nothing - `reviews` the problems its review finds in turn (then none), `checks` the planning check's problems,
    `points` what the planner finds beside the account, and what the message reader says with each message sent. Every model call is
    kept, with what it was given and the form it was asked for."""

    def __init__(self, served, message=MESSAGE, writes=(), reviews=(), checks=(), points=(), disputes=2):
        self.served, self.message, self.calls = served, message, []
        self.writes, self.reviews, self.reads = list(writes) or [account()], list(reviews), []
        self.checks, self.points, self.subject = list(checks), list(points), understanding(disputes=disputes)
        self.client_side = ("P1",)  # whose side the planner says they are on
        self.while_running, self.prompts = {}, {}
        scripted_answers(served, Scripted())
        self.first, served.model.structured = served.model.structured, self.structured

    def structured(self, prompt, schema, tier, **kwargs):
        self.calls.append((prompt.operation, prompt.user, schema))
        self.prompts[prompt.operation] = prompt.system
        meanwhile = self.while_running.pop(prompt.operation, None)
        if meanwhile is not None:
            meanwhile()
        if prompt.operation == message_reader.OPERATION:
            return self._given(self.reads.pop(0), tier)
        if prompt.operation == "core_intake_draft":
            out = self.writes.pop(0) if self.writes else changes()
            assert set(out) == set(schema["properties"]), "a test gives each call the form it asks for"
            return self._given(out, tier)
        if prompt.operation == "core_intake_review":
            found = self.reviews.pop(0) if self.reviews else []
            found = {"verdict": "revise" if found else "sound", "problems": found} if isinstance(found, list) else found
            return self._given(closely(found, schema, prompt), tier)
        if prompt.operation == "core_research_understand" and "client_side" in schema["properties"]:
            self.first(prompt, schema, tier, **kwargs)  # the stand-in's own research model is made here
            return self._given(planned(self.subject, client_side=self.client_side, account_points=self.points), tier)
        if prompt.operation == "core_research_revise":
            return self._given({"notes": "Corrected.", "understanding": planned(self.subject, client_side=self.client_side, account_points=self.points)}, tier)
        if prompt.operation == "core_research_check":
            return self._given({"verdict": "revise" if self.checks else "sound", "problems": self.checks}, tier)
        return self.first(prompt, schema, tier, **kwargs)

    @staticmethod
    def _given(data, tier):
        return ModelResult(None, deepcopy(data), tier, "synthetic", "fixture", Usage(1, 1, 0), 0, completion=Completion.COMPLETE)

    # What the advocate does.
    def send(self, **over):
        reply = self.served.client.post("/api/turn", json={"message": self.message, "turn_id": "turn-1", "steps": "interactive", **over})
        assert reply.status_code == 409 and reply.json()["detail"]["code"] == "waiting", reply.text
        return self.stop()

    def press(self, card=None, **over):
        """The stop's own move, as the page presses it, bound to the stop shown."""
        card = card or self.stop()
        move, = [go for go in card["gos"] if go["choice"] in steps.MOVES]
        return self.served.client.post("/api/turn/guide", json={
            "chat_id": CHAT, "turn_id": "turn-1", "choice": move["choice"], "at": card["at"],
            **({"disputes": move["disputes"]} if move["disputes"] else {}), **over})

    def go(self, choice, disputes=None):
        return self.served.client.post("/api/turn/go", json={"chat_id": CHAT, "turn_id": "turn-1", "choice": choice,
                                                             **({"disputes": disputes} if disputes else {})})

    def go_on(self):
        """Continue, after a run that did not finish."""
        return self.served.client.post("/api/turn/continue", json={"chat_id": CHAT, "turn_id": "turn-1"})

    def paper(self, text, name="Receipt.txt"):
        """A paper received, for a message to send; its reference."""
        self.served.app.documents.checker = Checker()
        reply = self.served.client.post("/api/documents", content=text.encode(), headers={"x-nm-document-name": name})
        assert reply.status_code == 201, reply.text
        return reply.json()["document_ref"]

    def say(self, words, kind="correction", papers=(), **over):
        """A message at the stop, with the papers it sends, and how the reader takes it."""
        self.reads.append({"kind": kind, "choice": None, "disputes": [], "critical": False, "corrects": "",
                           "said": "Taken as you say.", "ask": "", **over})
        return self.served.client.post("/api/turn/message", json={"chat_id": CHAT, "turn_id": "turn-1", "message": words,
                                                                  "document_refs": list(papers)})

    def to(self, after):
        """Each guided stop's move pressed until the stop named."""
        for _ in steps.GUIDED:
            if self.stop()["after"] == after:
                return self.stop()
            self.press()
        assert self.stop()["after"] == after, self.stop()["after"]
        return self.stop()

    def stops_at(self, operation):
        """The run fails as this operation's next call is made, as a restart would leave it."""
        def fail():
            raise RuntimeError("the server stopped here")
        self.while_running[operation] = fail

    def steers_at(self, operation, words):
        """The advocate steers the run with these words as this operation's next call is made."""
        def steer():
            reply = self.served.client.post("/api/turn/steer", json={"turn_id": "turn-1", "message": words})
            assert reply.status_code == 200, reply.text
        self.while_running[operation] = steer

    # What is shown and saved.
    def stop(self):
        return self.served.client.get(f"/api/chats/{CHAT}").json()["pending"]["stopped"]["waiting"]

    def held(self):
        return shown_of(self.served.store.load(chat_matter_id(OWNER, CHAT)))

    @property
    def record(self):
        return self.held()["go"]["guided"]

    @property
    def proposal(self):
        return self.held()["steps"]["understood"]["plan"]["proposal"]

    @property
    def understood(self):
        return self.proposal["understanding"]

    # What the models were given.
    def asked(self, operation):
        return [user for name, user, _ in self.calls if name == operation]

    def forms(self, operation, since=0):
        return [schema for name, _, schema in self.calls[since:] if name == operation]

    def reviewed(self):
        return [json.loads(user)["proposed_read_back"] for user in self.asked("core_intake_review")]

    def planned_on(self):
        """The account the planner was last given."""
        return json.loads(self.asked("core_research_understand")[-1].split("The account of the matter:\n", 1)[1])

    def operations(self, since=0):
        return [name for name, _, _ in self.calls[since:]]
