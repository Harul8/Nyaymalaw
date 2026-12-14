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
FINGERPRINT = "b54ea6ad159677bd06343f337564997818f3abc2c67123cf89d2ac6b59074bb0"


def test_every_move_and_tool_is_one_the_port_accepts_under_one_name():
    """D496 (2): the lead's moves, the library's tools, the search agent's hand-back and counsel's hand-over (D503) and the
    reviewer's report (D504) are offered to every agent as the provider's own tools, so each must meet the port's strict tool contract and no two may share a name."""
    from nm.shared.model_port import ToolDefinition

    offered = [*instructions.LEAD_MOVES.items(), *instructions.LIBRARY_TOOLS.items(), *instructions.SEARCH_AGENT_MOVES.items(),
               *instructions.COUNSEL_MOVES.items(), *instructions.REVIEWER_MOVES.items()]
    for name, move in offered:
        ToolDefinition(name, move["description"], move["parameters"])
    assert len({name for name, _ in offered}) == len(offered) == 18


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


#: R4.9 (D515 (4)): each kind of message, the parts D463 and D450 give it, and the field of the lead's move that carries each, in
#: order; then the fields code reads that are not a part shown (then: whether NM waits; case_file: shown on the board, D463).
PARTS = {
    "read_back": [("What I understood, any assumption marked", "understood"),
                  ("Before I research: only what the advocate alone can answer", "questions"),
                  ("The disputes as I see them, each with its legal question", "case_file")],
    "dispute_findings": [("its heading (the dispute's, from the case file)", "dispute"),
                         ("what the law requires and where the case stands on each", "law_and_facts"),
                         ("what is strong, what is weak and what can go wrong", "strong_and_weak"),
                         ("what the other side will say and the answer", "other_side"),
                         ("its time limit with the working", "time_limits"),
                         ("What I need from you", "need_from_you"),
                         ("what comes next", "next"), ("", "then"), ("", "case_file")],
    "ask_questions": [("each question", "questions"), ("", "then"), ("", "case_file")],
    "short_answer": [("each provision or judgment asked for, with a few lines on it", "passages"), ("", "case_file")],
    "full_advice": [("What I understood, any assumption marked", "understood"),
                    ("In short: the first thing to do", "first_thing"),
                    ("each dispute", "disputes"),
                    ("What I need from you", "need_from_you"), ("", "case_file")],
}
#: The parts within them: each question (D463 (1), (3); D450, while NM works), each dispute of the full advice (D450 (2), (3),
#: (4)), each time limit (D450 (4); D451) and each passage of a short answer (D463 (4)).
WITHIN = {
    "question": (instructions.QUESTION, ["question", "why", "choices", "would_assume"]),
    "full advice's dispute": (instructions.LEAD_MOVES["full_advice"]["parameters"]["properties"]["disputes"]["items"],
                              ["dispute", "to_do", "have_ready", "advice", "could_go_wrong", "next_steps", "time_limits"]),
    "time limit": (instructions.TIME_LIMIT, ["step", "provision", "working", "last_day", "days_left"]),
    "short answer's passage": (instructions.LEAD_MOVES["short_answer"]["parameters"]["properties"]["passages"]["items"],
                               ["label", "says"]),
}


def test_each_kind_of_message_has_the_parts_d463_and_d450_give_it_each_required():
    from nm.engine.lead import SPEAKING

    assert sorted(PARTS) == sorted(SPEAKING)
    for kind, parts in PARTS.items():
        schema = instructions.LEAD_MOVES[kind]["parameters"]
        assert list(schema["properties"]) == [field for _, field in parts], kind
        assert schema["required"] == list(schema["properties"]) and schema["additionalProperties"] is False, kind
    for name, (schema, fields) in WITHIN.items():
        assert list(schema["properties"]) == fields, name
        assert schema["required"] == fields and schema["additionalProperties"] is False, name
    understood = [instructions.LEAD_MOVES[kind]["parameters"]["properties"]["understood"]["description"]
                  for kind in ("read_back", "full_advice")]
    assert all("mark anything you assume as an assumption" in each for each in understood), "D450 (1), D463 (1)"
    confirmed = instructions.CASE_FILE["items"]["properties"]["confirmed"]["description"]
    assert "asking for the whole work at once" in confirmed, "one go confirms each dispute the lead finds (D516 (3))"
