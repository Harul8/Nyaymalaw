"""The matter as the model reads it (Revamped build plan R3.1; D450, D454 (3), D456, D469; 8 Dec 2026).

Code puts the whole conversation and every page of every paper before the model as they were saved: the advocate's messages,
NM's earlier answers and each page of each paper, each under its own label. Code never summarises, selects or rewords.

Labels: M for each message in the advocate's own words (a message, an answer to a question NM asked, a message sent while NM
worked), D for each page, numbered in the order they first came. A later turn therefore gives every earlier message and page
the label it had before, since the saved conversation is never changed (P46). A paper sent again keeps its first labels and
is shown once, as last read. A page that could not be read is marked with why (D454 (3)); a page whose text layer carries
text that does not show is marked as carrying it, and that text is never here (D469, R3.6).

What code says around the papers and messages is in instructions.py, with every other word the engine says to the model.
"""
from __future__ import annotations

from dataclasses import dataclass

from nm.core_engine import questions
from nm.engine import instructions as words


@dataclass(frozen=True)
class Place:
    """What one label names. text: its exact words ("" for a page not read)."""

    label: str
    kind: str
    turn_id: str
    text: str
    part: str = "message"
    name: str = ""
    page: int | None = None
    document_ref: str = ""
    readable: bool = True
    hidden_text: bool = False


@dataclass(frozen=True)
class MatterView:
    """The matter as the model reads it, and what each label names."""

    text: str
    places: dict

    def label_map(self) -> dict:
        """What is saved with the turn: each label and what it names, without its words, which the saved conversation holds."""
        out = {}
        for label, place in self.places.items():
            entry = {"kind": place.kind, "turn_id": place.turn_id, "part": place.part}
            if place.kind == "page":
                entry.update(document_ref=place.document_ref, page=place.page)
            out[label] = entry
        return out


def read_matter(rows, *, turn_id, message, documents=(), asked=None, arrived=()) -> MatterView:
    """The matter as the model reads it: the saved turns (rows, as the conversation store checked them) and the turn being
    worked - its message, the papers sent with it (as documents.turn_material gives them), what it has asked the advocate so
    far (questions.Asking.state()) and the messages the advocate has sent while NM worked."""
    turns = [(row["turn_id"], row["message"], row.get("documents", ()), row.get("asked"), (), _answer(row))
             for row in rows]
    turns.append((turn_id, message, tuple(documents), asked, tuple(arrived), ""))
    conversation, places, papers = [f"## {words.MATTER}"], {}, {}

    def say(text, turn, part):
        label = f"M{sum(place.kind == 'message' for place in places.values()) + 1}"
        places[label] = Place(label, "message", turn, text, part=part)
        conversation.append(f"[{label}] {words.ADVOCATE}:\n{text}")
        return label

    for turn, text, sent, asked_then, arrived_then, answer in turns:
        label = say(text, turn, "message")
        for document in sent:
            _arrived(papers, document, label)
        for entry in (questions.conversation_rows(turn, asked_then) if asked_then else ()):
            if entry["speaker"] == "advocate":
                say(entry["text"], turn, "answer:" + entry["source_id"].rsplit(":", 1)[1])
            else:
                conversation.append(entry["text"])
        for number, extra in enumerate(arrived_then, 1):
            say(extra, turn, f"arrived:{number}")
        if answer:
            conversation.append(f"{words.EARLIER_ANSWER}:\n{answer}")
    shown = _papers(papers, places)
    return MatterView("\n\n".join(conversation + shown), places)


def _answer(row):
    return "\n\n".join(element["text"] for element in row["response"]["elements"] if element["text"].strip())


def _arrived(papers, document, label):
    """A paper as it came with a message: a new paper is listed in the order it came; one sent again keeps its place and is
    then shown as this later copy read it (a page read again from its image, or corrected)."""
    key = document["document_ref"].rsplit("-", 1)[0]
    paper = papers.setdefault(key, {"name": document["name"], "turn": None, "sent_with": [], "pages": {},
                                    "recording": bool(document.get("recording"))})
    paper["sent_with"].append(label)
    for page in document["pages"]:
        paper["pages"][page["number"]] = (document["document_ref"], page)
    for page in document["unread"]:
        paper["pages"][page["number"]] = (document["document_ref"], page)


def _papers(papers, places):
    if not papers:
        return []
    shown, count = [f"## {words.PAPERS}"], 0
    first_turn = {place.label: place.turn_id for place in places.values()}
    for paper in papers.values():
        sent_with = ", ".join(f"[{label}]" for label in paper["sent_with"])
        turn = first_turn[paper["sent_with"][0]]
        for number in sorted(paper["pages"]):
            ref, page = paper["pages"][number]
            count += 1
            label = f"D{count}"
            readable = "text" in page
            hidden = page.get("hidden_text") is True
            places[label] = Place(label, "page", turn, page["text"] if readable else "", part="page", name=paper["name"],
                                  page=number, document_ref=ref, readable=readable, hidden_text=hidden)
            head = (words.RECORDING_HEADER.format(name=paper["name"], sent_with=sent_with) if paper["recording"]
                    else words.PAGE_HEADER.format(name=paper["name"], page=number, sent_with=sent_with))
            body = page["text"] if readable else f"{words.UNREADABLE} ({page['reason']})"
            shown.append(f"[{label}] {head}\n{body}" + (f"\n{words.HIDDEN_TEXT}" if hidden else ""))
    return shown
