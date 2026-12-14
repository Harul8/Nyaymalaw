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
#: recorded on R4.2. D499 (owner, 9 Dec 2026, plan row R0.58: 'Approve as drafted'): R4.3's words - the library's eight tools
#: (LIBRARY_TOOLS, with WHERE), the search agent's hand-back (SEARCH_AGENT_MOVES), what code says to a search agent and to the
#: lead of a hand-back, how each tool's result reads, and NOTE_WORDS - added exactly as recorded on R4.3. D500 (owner, 9 Dec
#: 2026, plan row R0.59: 'Yes, with these words'): the hand-back's paragraphs field and PARAGRAPHS_NOT_SHOWN, as recorded there.
#: D503 (owner, 9 Dec 2026, plan row R0.62: 'Approve as drafted'): R4.4's words - opposing counsel's hand-over (COUNSEL_MOVES),
#: what code says to counsel and what it puts before the lead of counsel's case - added exactly as recorded on R4.4.
#: D504, D505 (taken by Claude on the owner's instruction of 9 Dec 2026, 'take your decisions and continue with the build,
#: don't wait for me'; plan rows R0.63, R0.64; for the owner to read): R6.1's and R6.2's words - the reviewer's report
#: (REVIEWER_MOVES), what code says to the reviewer and to the lead of a review, and the held-back lines.
#: D506-D509 (taken by Claude on the owner's instructions of 9 Dec 2026, 'take your decisions and continue with the build'
#: and 'Yes, start R5'; plan rows R0.65-R0.68; for the owner to read): what code's checks (R5) tell the lead of each failure,
#: and the advocate-facing lines where a point is held back after two corrections.
#: D510, D511 (taken by Claude on the owner's instructions of 9 Dec 2026, 'Yes, go on'; plan rows R0.69, R0.70; for the owner
#: to read): what code's checks of names, amounts, dates and workings tell the lead (R5.3, R5.5).
#: D512 (taken by Claude on the owner's instructions of 9 Dec 2026, 'Yes, start R5.9'; plan row R0.71; for the owner to read):
#: the full advice's part for every confirmed dispute, and code's words when one is not covered (R5.9).
#: D515 (taken by Claude on the owner's instructions of 9 Dec 2026, 'Yes, start R4.9'; plan row R0.74; for the owner to read):
#: the full advice's 'What I understood' marks anything assumed as an assumption (D450 (1)).
#: D516 (taken by Claude on the owner's instructions of 9 Dec 2026, 'Yes, start R4.5'; plan row R0.75; for the owner to read):
#: a dispute is confirmed by the advocate's request for the whole work at once as well (D516 (3)), and AFTER_WAITING.
#: D517 (taken by Claude on the owner's instructions of 9 Dec 2026, 'Yes, start R4.7'; plan row R0.76; for the owner to read):
#: what code's checks of each question tell the lead, the held-back line for a question, and an answer given while NM worked.
#: D518 (taken by Claude on the owner's instructions of 9 Dec 2026, 'Yes, start R4.8'; plan row R0.77; for the owner to read):
#: what code tells the lead when a full advice is not shown because the advocate wrote while it was checked.
#: D521 (taken by Claude on the owner's instruction of 14 Dec 2026 to delete the legacy code; plan row R0.80): the words that
#: only the 8 December loop used (its system words, look-up and write steps and their two schemas, and four headings) went
#: with the loop. No word any live role is given changed.
#: D522 (owner, 14 Dec 2026, plan row R0.81, "'Five to ten plain lines' -- agreed"): the read-back's and the full
#: advice's "understood" ask for it "briefly, in plain lines" instead of "in five to ten plain lines".
#: 14 Dec 2026: the owner approved the exact lead wording making read-back optional and the next step dependent on the request.
#: D526 (owner, 14 Dec 2026, plan rows R4.17-R4.21: 'Approve as drafted', 'Approve and build' and, on the lead's words
#: redrafted with its team, 'yes use it'): the lead's words, naming opposing counsel only while it is on; the reviewer's; the
#: three new actions, with the five kinds of message gone; and what code says of them.
FINGERPRINT = "af72f886ea1c4ed9380fecc80b6b0e71db0fe7df7c06e728013aae3bebc34e68"


def test_every_move_and_tool_is_one_the_port_accepts_under_one_name():
    """D496 (2): the lead's moves, the library's tools, the search agent's hand-back and counsel's hand-over (D503) and the
    reviewer's report (D504) are offered to every agent as the provider's own tools, so each must meet the port's strict tool contract and no two may share a name."""
    from nm.shared.model_port import ToolDefinition

    offered = [*instructions.LEAD_MOVES.items(), *instructions.LIBRARY_TOOLS.items(), *instructions.SEARCH_AGENT_MOVES.items(),
               *instructions.COUNSEL_MOVES.items(), *instructions.REVIEWER_MOVES.items()]
    for name, move in offered:
        ToolDefinition(name, move["description"], move["parameters"])
    assert len({name for name, _ in offered}) == len(offered) == 16


def test_every_note_the_library_gives_has_its_words_and_searches_look_where_the_library_does():
    """D499: each of the library's notes is put to the model in its approved sentence, and the places a search may look are the
    library's own."""
    from nm.engine import library

    assert set(library.NOTES) <= set(instructions.NOTE_WORDS)
    assert instructions.WHERE == library.WHERE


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


#: D526 (2), (7): the lead's actions; replying needs none of them.
ACTIONS = ["keep_case_file", "work_out_time_limit", "put_question", "send_search_agents", "send_opposing_counsel"]


def test_the_leads_actions_are_those_d526_gives_it_each_field_required():
    assert list(instructions.LEAD_MOVES) == ACTIONS
    for name, schema in [(name, move["parameters"]) for name, move in instructions.LEAD_MOVES.items()] + [
            ("question", instructions.QUESTION), ("time limit", instructions.TIME_LIMIT)]:
        assert schema["required"] == list(schema["properties"]) and schema["additionalProperties"] is False, name


def test_opposing_counsel_is_named_to_the_lead_only_while_it_is_on():
    """D526: the lead is told only of what it has."""
    assert "Opposing counsel" in instructions.lead_words(counsel=True)
    assert "Opposing counsel" not in instructions.lead_words(counsel=False)
    assert instructions.LEAD == instructions.lead_words(counsel=True)
