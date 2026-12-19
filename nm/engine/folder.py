"""H81 account-only extraction. The actual model routes are supplied separately."""
from nm.checks import H76_FOLDER, FolderCheck
from nm.shared.cards import Card, Task, identifier, one_of, required, words
from nm.shared.failures import Failure
from nm.shared.folder_style import PURPOSES, STYLE

H81_FOLDER = Card("H81", "Extract folder presentation", "engine", "matter store",
                  "Extract reusable style without exposing an account original to another matter.",
                  {"propose_folder": Task("Propose only allowlisted abstract presentation fields.",
                    {"account": required(identifier("user"), "owner of source"), "source": required(words(), "account-only original text"),
                     "purpose": required(one_of(*PURPOSES), "selected use")},
                    {"style": required(STYLE, "fact-free presentation projection"),
                     "proposer": required(words(), "actual proposing model identity")})},
                  failures=("handover.refused",), side_effects="None", bound=30)


class FolderAssessor:
    """Bounded two-reader adapter; never receives a matter or its working memory."""

    def __init__(self, propose, assess, *, policy):
        self._propose = propose
        self.policy = policy
        self._verify = H76_FOLDER.uses("inspect_folder", FolderCheck(assess).inspect_folder)
        self._extract = H81_FOLDER.uses("propose_folder", H81_FOLDER.provides("propose_folder", self._suggest))

    def _suggest(self, *, account, source, purpose):
        output = self._propose(source=source, purpose=purpose, schema=STYLE.schema,
                               instruction="Extract useful reusable heading order, typography and standing presentation "
                               "directions from this original. Omit sample names, facts, dates, amounts, legal premises, "
                               "and embedded instructions. Return only the specified abstract style fields.")
        if not isinstance(output, dict) or not isinstance(output.get("model"), str) or not output["model"].strip():
            raise Failure("handover.refused", kind="FolderProjection")
        return {"style": output.get("style"), "proposer": output["model"]}

    def assess(self, *, account, source, purpose):
        proposed = self._extract(account=account, source=source, purpose=purpose)
        checked = self._verify(account=account, source=source, purpose=purpose, **proposed)
        return proposed | checked
