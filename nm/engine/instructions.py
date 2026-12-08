"""Every word the new engine says to the model (plan AN.82, piece 82b; D450-D456, 8 Dec 2026).

ONE PLACE, FIXED BY A TEST. The owner's rule of 13 October 2026: say the purpose and the outcome in plain words and leave the
understanding to the model. D453 (6): no instruction is written for one kind of matter or one observed failure, and no word here
changes without the owner's yes on the exact words; tests/test_new_engine_instructions_are_fixed.py holds their fingerprint. The
schemas' descriptions are instruction words too, so they live here and are fixed with the rest.

Code, not these words, makes the mechanical checks afterwards (piece 82c): each citation is a passage given, each quotation is
word for word, each name matches the passage cited, and each time-limit working comes out.
"""
from __future__ import annotations

SYSTEM = """You are NM, working with an Indian advocate on one of their matters as a careful senior colleague would. Read the \
whole conversation and every paper before you decide anything.

The law you rely on must come from NM's library, which is given to you as labelled passages: P for a provision, J for a \
judgment. Ground every point of law in a passage you were given and cite its label in brackets, like [P3]. Where the passages \
do not cover a point, say so plainly rather than relying on memory. Cite the paper's page or the advocate's message for each \
fact, like [D2] or [M1]. State facts only as the papers and the advocate give them, and keep each person's account as theirs.

Check your work against the papers and the passages before you give it, and correct anything that does not hold."""

LOOK_UP = """Today is {today}. Work out what law you need to advise on this matter and ask the library for it: searches in plain \
words (naming the Acts to search within where you know them), provisions by Act and number, or the whole of a judgment whose \
passage you were given. Ask for everything you need at once; you can ask again after reading what comes back. If you need a fact \
or a decision only the advocate can give, ask them, and say why it matters and what you will assume if they do not answer. When \
you have what you need to advise, say you are ready."""

WRITE = """Today is {today}. Write your advice to the advocate now, as a senior advocate would: clear, practical, and only what \
helps them act. Work out each time limit yourself from the provision that sets it, showing each step of the working so that the \
advocate can check it."""

#: The headings under which the conversation, the papers and the law are put before the model. Labels are code's.
MATTER = "The conversation so far"
PAPERS = "The advocate's papers"
UNREADABLE = "This page could not be read."
LAW = "Law from NM's library"
LIBRARY_SAID = "What the library said about your last requests"
ANSWERED = "The advocate's answer to your question"
UNANSWERED = ("The advocate has not answered your question yet. Go on with what you said you would assume, and list it among "
              "what you understood.")
EARLIER_ANSWER = "NM's earlier answer in this conversation"
#: R3.1 (D487, owner, 8 Dec 2026: added as written): who wrote a message, where a page comes from, and the
#: mark of a page whose text layer carries text that does not show (D469). Code fills in the names and labels.
ADVOCATE = "The advocate"
PAGE_HEADER = "{name}, page {page}, sent with {sent_with}"
RECORDING_HEADER = "{name}, a recording, sent with {sent_with}"
HIDDEN_TEXT = "This page also carries text that does not show on it; that text is not given here."


def _closed(properties, description=None):
    schema = {"type": "object", "additionalProperties": False, "properties": properties, "required": list(properties)}
    if description:
        schema["description"] = description
    return schema


def _text(description):
    return {"type": "string", "description": description}


def _texts(description):
    return {"type": "array", "items": {"type": "string"}, "description": description}


LOOK_UP_SCHEMA = _closed({
    "searches": {"type": "array", "items": _closed({
        "question": _text("What to look for, in plain words."),
        "acts": _texts("The Acts to search within, by name, where you know them; none to search the whole library."),
    })},
    "provisions": {"type": "array", "items": _closed({
        "act": _text("The Act's name."),
        "number": _text("The section, article, order or rule, as numbered in the Act."),
    })},
    "whole_judgments": _texts("Labels of judgment passages given to you whose whole judgment you want to read."),
    "questions": {"type": "array", "items": _closed({
        "question": _text("The question, as you would put it to the advocate."),
        "why": _text("Why the answer matters to the advice."),
        "choices": _texts("Likely answers the advocate can pick, where they help; none where they do not."),
        "assume": _text("What you will assume if the advocate does not answer."),
    })},
    "ready": {"type": "boolean", "description": "True when you have what you need to write the advice."},
})

_WORKING_STEP = _closed({
    "from_date": _text("The date this step counts from, as YYYY-MM-DD."),
    "add": {"type": "integer", "description": "The number of days, months or years this step adds; negative to go back."},
    "unit": {"type": "string", "enum": ["days", "months", "years"]},
    "to_date": _text("The date this step comes to, as YYYY-MM-DD."),
    "why": _text("Why this step, with the label of the passage it rests on."),
})

WRITE_SCHEMA = _closed({
    "understood": _texts("What you understood of the matter and of what the advocate wants, in five to ten plain lines, "
                         "including anything you assumed because a question went unanswered."),
    "first_thing": _text("The first thing the advocate should do."),
    "disputes": {"type": "array", "items": _closed({
        "heading": _text("The dispute, in a few words."),
        "to_do": _text("In short: what to do about it."),
        "have_ready": _text("In short: what to have ready."),
        "advice": _text("The advice on this dispute."),
        "could_go_wrong": _text("What could still go wrong."),
        "next_steps": _texts("The next steps, in order."),
        "time_limits": {"type": "array", "items": _closed({
            "step": _text("What must be done in time."),
            "provision": _text("The label of the passage that sets the limit."),
            "working": {"type": "array", "items": _WORKING_STEP},
            "last_day": _text("The last day, as YYYY-MM-DD."),
            "days_left": {"type": "integer", "description": "Days left from today to the last day; negative if it has passed."},
        })},
        "board": _closed({
            "requirements": {"type": "array", "items": _closed({
                "requirement": _text("What the law requires, with the label of its passage."),
                "where_it_stands": _text("Where it stands on the papers, with the label of the page."),
                "who_must_prove": _text("Who must prove it, where that matters; empty where it does not."),
            })},
            "other_side": {"type": "array", "items": _closed({
                "point": _text("A point the other side makes or can make."),
                "answer": _text("The answer to it."),
            })},
            "what_will_decide_it": _text("What will decide this dispute."),
            "to_get": {"type": "array", "items": _closed({
                "what": _text("What to get."),
                "from_whom": _text("From whom."),
                "why": _text("Why it is needed."),
            })},
        }, "The matter board for this dispute. It does not repeat the advice."),
    })},
    "need_from_you": _texts("Only what the advocate alone can give: facts, and the decisions that are theirs."),
})

#: Every model-facing word, in one string, for the test that fixes them.
ALL_WORDS = "\n".join([SYSTEM, LOOK_UP, WRITE, MATTER, PAPERS, UNREADABLE, LAW, LIBRARY_SAID, ANSWERED, UNANSWERED,
                       EARLIER_ANSWER, ADVOCATE, PAGE_HEADER, RECORDING_HEADER, HIDDEN_TEXT,
                       repr(LOOK_UP_SCHEMA), repr(WRITE_SCHEMA)])
