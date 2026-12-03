"""A new matter's factual read-back for the tests of it (plan AN.62): a writer's draft in the form research.INTAKE_SCHEMA asks for,
a scripted writer and reviewer of it, and the read-back NM admits. Every person and paper is invented."""
from copy import deepcopy

from nm.core_engine import research
from nm.core_engine.calls import TurnCalls
from tests.test_core_research import Model, _result, context, understanding  # noqa: F401 (understanding: the planner's, lent on)

SELLER = "Asha told me that she delivered the timber on 4 March."
BUYER = "Bela says that no timber ever reached her yard."
MESSAGE = f"{SELLER} {BUYER}"


def fact(identity, speaker, statement, words, certainty="reported", reported_by=""):
    return {"id": identity, "speaker": speaker, "reported_by": reported_by, "statement": statement, "advocate_words": words,
            "certainty": certainty}


def party(who, *shows, parts=(), acts_for=""):
    return {"who": who, "role_facts": list(shows), "parts": list(parts), "acts_for": acts_for}


def line(*shows, comparison=""):
    return {"facts": list(shows), "comparison": comparison}


#: The text code gives the two assertions of draft(), in every view.
ASHA = "According to Asha, she delivered the timber on 4 March."
BELA = "According to Bela, no timber ever reached her yard."
DIFFER = "These two accounts differ on whether the timber reached Bela's yard."


def draft(**over):
    """A factual read-back as the writer gives it (D372): each assertion once, and the views that choose them."""
    return {"summary": [line("F1"), line("F1", "F2", comparison=DIFFER)], "asked": [], "ruled_out": [],
            "parties": [party("Asha", "F1"), party("Bela", "F2")], "subjects": [],
            "facts": [fact("F1", "Asha", "she delivered the timber on 4 March", SELLER),
                      fact("F2", "Bela", "no timber ever reached her yard", BUYER)],
            **over}


def problem(*items, said="The account is given to the wrong speaker."):
    return {"problem": said, "fix": "Give the account to the person who gave it.", "items": list(items)}


class Intake(Model):
    """The drafts and the reviews given, in turn; the last of each again where there are no more. A review is its problems."""

    def __init__(self, drafts, reviews):
        super().__init__()
        self.drafts, self.reviews, self.schemas = list(drafts), list(reviews), []

    def structured(self, prompt, schema, tier, **kwargs):
        self.calls.append(prompt)
        given = self.drafts if prompt.operation == "core_intake_draft" else self.reviews
        out = given.pop(0) if len(given) > 1 else given[0]
        if prompt.operation == "core_intake_review":
            self.schemas.append(schema)
            out = {"verdict": "revise" if out else "sound", "problems": out} if isinstance(out, list) else out
        return _result(deepcopy(out), tier)

    @property
    def operations(self):
        return [call.operation for call in self.calls]


def read_back(drafts, reviews, message=MESSAGE, documents=()):
    ctx = context(message)
    if documents:
        ctx["documents"] = list(documents)
    model = Intake(drafts, reviews)
    plan = research.intake(TurnCalls(model), ctx)
    return plan["proposal"], plan, ctx, model


def page(number, text, name="Delivery note", document=1):
    return {"source_id": f"t1:d{document}p{number}", "turn_id": "t1", "speaker": "document", "record_role": "supplied_document",
            "text": text, "document": {"name": name, "page": number, "read_by": "text"}}
