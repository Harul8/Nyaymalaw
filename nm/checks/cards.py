"""The card code's checks provides (docs/03_design/part-08-checks.md, section 2)."""
from __future__ import annotations

from nm.matter_store.cards import ALWAYS
from nm.shared.cards import Card, Task, group, identifier, many, optional, required, whole_number, words

_takes = {
    "account": required(identifier("user"), "the account"),
    "matter": required(identifier("matter"), "the matter"),
    "words": required(words(), "the reply's words"),
}

H24 = Card(
    "H24", "Check a reply", "code's checks", "the engine",
    "Check a reply or draft before it can be shown.",
    # Dates and amounts come with S9, the review with S11, drafts with S21, and the notes code adds with the slices they speak of.
    {"check": Task("Looks at every label and every quotation in the reply.", takes=_takes, gives={
        "faults": required(many(group(
            about=required(words(), "the words it is about, as they stand in the reply"),
            wrong=required(words(), "what is wrong, in plain words that the lead can act on"),
            source=optional(words(), "what the source says"))), "what is wrong, in the reply's own order. None, if it passed"),
        "labels": required(whole_number(), "how many labels were checked"),
        "quotations": required(whole_number(), "how many quotations were checked"),
    }),
     "withhold": Task("Takes out each point that still fails, and says in its place what was withheld and why.", takes=_takes, gives={
        "words": required(words(), "the reply, with its gaps marked"),
        "withheld": required(whole_number(), "how many points were taken out"),
    })},
    failures=ALWAYS, side_effects="None", bound=1)
