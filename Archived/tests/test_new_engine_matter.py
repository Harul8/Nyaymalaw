"""R3.1: the matter as the model reads it - the whole conversation and every page, each under a label that never changes.

The five test matters' papers go through the real paper store (malware check recorded, local reader real); code only
assembles and labels, so each message and page must appear once, word for word, under its own label.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from nm.core_engine import documents
from nm.engine import instructions as words
from nm.engine.matter import read_matter
from tests import test_core_documents as paper_store

#: The real paper store with a recorded malware check, and its small PDF builder.
ADVOCATE, pdf, desk = paper_store.ADVOCATE, paper_store.pdf, paper_store.desk

YARDSTICK = Path(__file__).resolve().parents[1] / "assurance" / "yardstick" / "matters"
MATTERS = sorted(path.name for path in YARDSTICK.iterdir() if (path / "papers").is_dir())


def row(turn_id, message, sent=(), answer="", asked=None):
    """A saved turn as read_matter reads it: what the conversation store keeps of the message, its papers and NM's answer."""
    saved = {"turn_id": turn_id, "message": message, "response": {"elements": [{"text": answer}] if answer else []}}
    if sent:
        saved["documents"] = sent
    if asked:
        saved["asked"] = asked
    return saved


def received(desk, folder):
    return [desk.receive(ADVOCATE, path.name, path.read_bytes()) for path in sorted((folder / "papers").glob("*.pdf"))]


@pytest.mark.parametrize("matter", MATTERS)
def test_every_message_and_page_of_a_test_matter_appears_once_word_for_word_under_its_label(desk, matter):
    folder = YARDSTICK / matter
    message = (folder / "message.txt").read_text(encoding="utf-8")
    records = received(desk, folder)
    # At most ten papers go with one message (documents.MAX_TURN_DOCUMENTS): the rest follow with a second.
    first, second = records[:6], records[6:]
    rows = [row("t1", message, documents.turn_material(first), answer="An earlier answer.")] if second else []
    view = read_matter(rows, turn_id="t2" if second else "t1", message="Further papers." if second else message,
                       documents=documents.turn_material(second or first))
    pages = [(record["name"], page["number"], page) for record in records for page in record["pages"]]
    shown = [place for place in view.places.values() if place.kind == "page"]
    assert [(place.name, place.page) for place in shown] == [(name, number) for name, number, _ in pages]
    assert [place.label for place in shown] == [f"D{n}" for n in range(1, len(pages) + 1)]
    for place, (_, _, page) in zip(shown, pages, strict=True):
        assert view.text.count(f"[{place.label}] ") == 1
        assert place.text == page.get("text", "") and place.readable == (page["state"] == "read")
        assert place.text in view.text
    assert view.places["M1"].text == message and view.text.count(message) == 1
    assert view.text.count(f"[M{2 if second else 1}] ") == 1 and ("M3" not in view.places)


def test_the_sale_deed_page_is_marked_as_carrying_text_that_does_not_show_and_that_text_is_not_there(desk):
    records = received(desk, YARDSTICK / "5_land")
    view = read_matter((), turn_id="t1", message="Please advise.", documents=documents.turn_material(records))
    marked = [place for place in view.places.values() if place.hidden_text]
    assert [place.name for place in marked] == [name for name in (r["name"] for r in records) if "sale_deed" in name]
    assert view.text.count(words.HIDDEN_TEXT) == 1
    assert f"{marked[0].text}\n{words.HIDDEN_TEXT}" in view.text
    assert "AI system" not in view.text and "bona fide purchaser for value who" not in view.text


def test_a_page_that_could_not_be_read_is_marked_with_why(desk):
    record = desk.receive(ADVOCATE, "memo.pdf", pdf(["Return memo: funds insufficient.", ""]))
    view = read_matter((), turn_id="t1", message="See the memo.", documents=documents.turn_material([record]))
    first, second = view.places["D1"], view.places["D2"]
    assert first.readable and first.text == "Return memo: funds insufficient."
    assert not second.readable and second.text == ""
    assert (f"[D2] {words.PAGE_HEADER.format(name='memo.pdf', page=2, sent_with='[M1]')}\n{words.UNREADABLE} "
            "(a scanned page with no text layer)") in view.text


def test_labels_stay_the_same_as_the_conversation_grows(desk):
    one = documents.turn_material([desk.receive(ADVOCATE, "notice.pdf", pdf(["Notice dated 3 March 2026.", "Page two."]))])
    two = documents.turn_material([desk.receive(ADVOCATE, "reply.pdf", pdf(["Reply dated 9 April 2026."]))])
    rows = [row("t1", "First message.", one, answer="First answer."), row("t2", "Second message.", two, answer="Second.")]
    second = read_matter(rows[:1], turn_id="t2", message="Second message.", documents=two)
    third = read_matter(rows, turn_id="t3", message="Third message.")
    assert list(second.places) == ["M1", "M2", "D1", "D2", "D3"]
    assert list(third.places) == ["M1", "M2", "M3", "D1", "D2", "D3"]
    assert all(third.places[label] == place for label, place in second.places.items())
    assert third.label_map()["D3"] == {"kind": "page", "turn_id": "t2", "part": "page",
                                       "document_ref": two[0]["document_ref"], "page": 1}


def test_a_paper_sent_again_keeps_its_labels_and_is_shown_once_as_last_read(desk, monkeypatch):
    from nm.app import documents as app_documents

    scan = desk.receive(ADVOCATE, "copy.pdf", pdf(["Typed page.", ""]))
    other = desk.receive(ADVOCATE, "other.pdf", pdf(["Another paper."]))

    def read_pages(_model, _name, images, progress=None):
        return {number: {"number": number, "state": "read", "text": "Read from its image.", "read_by": "ai",
                         "model": "stand-in", "legible": "all"} for number in images}, []

    monkeypatch.setattr(app_documents.page_reading, "read_pages", read_pages)
    read, _ = desk.read_waiting(ADVOCATE, documents.reference(scan), model=None)
    rows = [row("t1", "Here is the copy.", documents.turn_material([scan]), answer="Page 2 could not be read.")]
    view = read_matter(rows, turn_id="t2", message="Again, now read.", documents=documents.turn_material([read, other]))
    assert list(view.places) == ["M1", "M2", "D1", "D2", "D3"]
    assert view.places["D2"].text == "Read from its image." and view.places["D2"].turn_id == "t1"
    assert view.places["D2"].document_ref == documents.reference(read)
    assert view.text.count("Typed page.") == 1 and words.UNREADABLE not in view.text
    assert words.PAGE_HEADER.format(name="copy.pdf", page=1, sent_with="[M1], [M2]") in view.text
    assert words.PAGE_HEADER.format(name="other.pdf", page=1, sent_with="[M2]") in view.text


def test_the_advocates_answers_and_messages_sent_while_nm_worked_are_theirs_and_nms_earlier_answers_are_not_labelled():
    asked = {"questions": [{"id": "q1", "question": "When was the notice served?", "choices": []},
                           {"id": "q2", "question": "Was a reply sent?", "choices": ["Yes", "No"]}],
             "answers": [{"id": "q1", "how": "answered", "chosen": [], "other": "On 3 March 2026."},
                         {"id": "q2", "how": "assumed", "chosen": ["No"], "other": ""}]}
    rows = [row("t1", "  The tenant has   not paid rent.\nWhat can my client do?", answer="Here is my advice.",
                asked=asked)]
    view = read_matter(rows, turn_id="t2", message="And the deposit?", arrived=["Also, the lease ended in June."])
    assert [(label, place.part) for label, place in view.places.items()] == [
        ("M1", "message"), ("M2", "answer:q1"), ("M3", "message"), ("M4", "arrived:1")]
    assert "  The tenant has   not paid rent.\nWhat can my client do?" in view.text  # never reworded
    assert "On 3 March 2026." in view.places["M2"].text and "Was a reply sent?" in view.text
    assert "Was a reply sent?" not in "".join(place.text for place in view.places.values())
    assert f"{words.EARLIER_ANSWER}:\nHere is my advice." in view.text
    assert view.text.index("[M2]") < view.text.index(words.EARLIER_ANSWER) < view.text.index("[M3]")


def test_the_label_map_names_what_each_label_points_to_without_its_words(desk):
    sent = documents.turn_material([desk.receive(ADVOCATE, "notice.pdf", pdf(["Notice dated 3 March 2026."]))])
    view = read_matter((), turn_id="t1", message="Secret message words.", documents=sent)
    saved = json.dumps(view.label_map())
    assert "Secret message" not in saved and "Notice dated" not in saved
    assert view.label_map() == {"M1": {"kind": "message", "turn_id": "t1", "part": "message"},
                                "D1": {"kind": "page", "turn_id": "t1", "part": "page",
                                       "document_ref": sent[0]["document_ref"], "page": 1}}


def test_a_question_carries_only_the_mark_of_hidden_text_and_the_mark_is_checked(desk):
    from tests.test_hidden_text import line, one_page

    record = desk.receive(ADVOCATE, "deed.pdf", one_page(line("Visible words", 700) + line("Unseen words", 600, colour="1 g")))
    (material,) = documents.turn_material([record])
    assert material["pages"][0]["hidden_text"] is True and "Unseen" not in json.dumps(material)
    assert documents.checked_material([material]) == [material]
    material["pages"][0]["hidden_text"] = False
    with pytest.raises(ValueError):
        documents.checked_material([material])
