"""Exact combined owner feedback representation and assessed role identity."""
import copy

from nm.shared.cards import group, one_of, required, words
from nm.shared.failures import Failure

FEEDBACK_PROJECTION = group(excerpt=required(words(),"exact selected excerpt"),
                            note=required(words(),"advocate note"),mark=required(one_of("helpful","wrong"),"mark"),
                            kind=required(one_of("reply","draft"),"visible work metadata"))


def assessed_identity(model, context, projection, instruction):
    exact = copy.deepcopy(projection)
    result = model(context=list(context),projection=exact,instruction=instruction)
    if (exact != projection or not isinstance(result,dict) or result.get("approved") is not True
            or not isinstance(result.get("model"),str) or not result["model"].strip()):
        raise Failure("handover.refused",kind="FeedbackProtection")
    return result["model"]
