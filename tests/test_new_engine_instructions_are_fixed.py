"""The new engine's words to the model change only on the owner's yes (plan AN.82, piece 82b; D453 (6), 8 Dec 2026).

D453 (6): no model instruction is written for one kind of matter or one observed failure, and no instruction's wording changes
without the owner's yes on the exact words. Every model-facing word of the new engine - its instruction, its step words and its
schemas' descriptions - is in nm/engine/instructions.py, and this fixes them by their fingerprint.

IF THIS FAILS: do not update the fingerprint to make it pass. Put the exact old and new words to the owner; only on their yes record
the decision in the plan (row AN.82) and then change FINGERPRINT here, naming the decision.
"""
import ast
import hashlib
from pathlib import Path

from nm.engine import instructions

ROOT = Path(__file__).resolve().parent.parent

#: Drafted for 82b, 8 Dec 2026, and put to the owner for their yes on the exact words before any paid run. D487 (owner, 8 Dec
#: 2026, plan row R0.46): R3.1's four words around the matter (ADVOCATE, PAGE_HEADER, RECORDING_HEADER, HIDDEN_TEXT) added as
#: written. D494 (owner, 9 Dec 2026, plan row R0.53: 'Approve as drafted'): R4.1's shared opening and the words for the lead, a
#: search agent, opposing counsel and the reviewer (SHARED, LEAD, SEARCH_AGENT, OPPOSING_COUNSEL, REVIEWER) added exactly as
#: recorded on R4.1. D497 (owner, 9 Dec 2026, plan row R0.56: 'Approve as drafted'): R4.2's words - the lead's moves
#: (LEAD_MOVES, with QUESTION, TIME_LIMIT, CASE_FILE, STATES and THEN) and what code says back to the lead - added exactly as
#: recorded on R4.2.
FINGERPRINT = "373813a3359302b3a711be8faac96200dd1df8170271edce877f9c9f77e44016"


def test_each_of_the_leads_moves_is_a_tool_the_port_accepts():
    """D496 (2): the lead's moves are offered as the provider's own tools, so each must meet the port's strict tool contract."""
    from nm.shared.model_port import ToolDefinition

    for name, move in instructions.LEAD_MOVES.items():
        ToolDefinition(name, move["description"], move["parameters"])


def test_the_words_to_the_model_are_the_ones_agreed():
    assert hashlib.sha256(instructions.ALL_WORDS.encode("utf8")).hexdigest() == FINGERPRINT


def test_no_other_module_of_the_new_engine_writes_to_the_model():
    """The prompt is put together from instructions.py only: no other module of the engine holds a string long enough to be an
    instruction to the model (headers, labels and notes the library returns are short and say what happened, not what to do)."""
    for path in (ROOT / "nm" / "engine").glob("*.py"):
        if path.name == "instructions.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf8"))
        docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                      if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body
                      and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
        long = [node.value[:60] for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in docstrings and len(node.value.split()) > 25]
        assert not long, (path.name, long)
