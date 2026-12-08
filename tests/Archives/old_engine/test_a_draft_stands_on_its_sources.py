"""Plan AN.67, D383 (AN.62's step 5): a draft written from now on (contract v3) is reviewed while a rewrite is left, its paragraphs
are numbered and its verification composed by code, what each paragraph quotes, names and cites is tied by code to the passages it
rests on, what is still materially at fault is withheld where it stands with the reason, and every paragraph carries what it rests
on into the page and the Word file. A draft saved before reads as it did (tests/test_drafting.py, which scripts v2's rounds).

The template, the matter and the law below are invented for the test, and so is every person in them."""
import io
import json
import zipfile
from copy import deepcopy
from xml.etree import ElementTree

import pytest

from nm.core_engine import answer_sources, case_gathered, draft_checks, drafting, turn
from nm.core_engine import rounds as runner
from nm.shared.budget_contracts import Completion
from nm.shared.model_port import ModelError, ModelResult, Usage

ACT = "The Invented Timber Act, 1950"
TEMPLATE = {
    "id": "invented_petition", "version": 1, "title": "Petition", "law": {"act": ACT, "sections": ["9"]},
    "parts": [
        {"id": "parties", "title": "Parties", "for": "Name the petitioner.", "particulars": [{"id": "petitioner", "said": "the petitioner's name"}]},
        {"id": "facts", "title": "Facts", "for": "State the facts.", "numbered": "petition",
         "particulars": [{"id": "price", "said": "the price agreed"}, {"id": "delivered_on", "said": "the day of delivery"}]},
        {"id": "grounds", "title": "Grounds", "for": "Set out the grounds.", "numbered": "petition", "particulars": []},
        {"id": "relief", "title": "Relief", "for": "State the relief sought.", "particulars": [{"id": "relief_sought", "said": "the relief sought"}]},
        {"id": "sworn", "title": "Sworn statement", "for": "Set wording.", "particulars": [], "numbered": "petition", "basis": ["knowledge"],
         "wording": ["I, [[petitioner]], am the petitioner and the price was [[price]]."]},
        {"id": "verification", "title": "Verification", "for": "Set wording.", "particulars": [],
         "wording": ["I verify that [[verified]]. Verified at ______ on ______."]},
    ],
    "computed": {"verified": {"from": "petition", "as": "verified_paragraphs", "said": "what the paragraphs rest on for the deponent"}},
    "notes": ["Check the court's own form."]}
HELD = {(TEMPLATE["id"], TEMPLATE["version"]): TEMPLATE}

MESSAGE = "I act for Asha Verma. She says she delivered the timber on 4 March 2025 and was never paid. Draft the petition."
CONTEXT = {"position": "first", "conversation": [], "latest": {"source_id": "t1:advocate", "turn_id": "t1", "speaker": "advocate",
                                                               "record_role": "original_account", "text": MESSAGE},
           "current_records": {}, "saved_work": []}


def row(identity, kind, title, locator, text, **held):
    return {"id": identity, "kind": kind, "text": text, "speaker": None, "record_role": "retrieved_candidate", "title": title,
            "locator": locator, "digest": identity, "context_ids": [], "work_ids": ["t1:w1"], "coverage": [],
            "source_identity": held}


SOURCES = {one["id"]: one for one in [
    row("t1:advocate", "account", None, None, MESSAGE, source_id="t1:advocate", turn_id="t1"),
    row("doc:1", "document", "Bill.txt", "page 1", "Bill of 4 March 2025 to Bela Rao for timber: Rs. 80,000, due on delivery."),
    row("provision:9", "provision", ACT, "Section 9",
        "9. A seller who has delivered timber may sue for its price where the buyer has not paid within thirty days of delivery, unless "
        "the parties agreed otherwise in writing.", act_id="act"),
    row("provision:12", "provision", ACT, "Section 12", "12. A buyer may set off a defect in the timber notified within seven days.",
        act_id="act"),
    row("judgment:1", "judgment", "Ravi Timbers v Mohan Stores", "14",
        "A bill that records the price and the delivery is evidence of both, unless the buyer disputed it when it was received "
        "((1999) 3 SCC 77).", case_id="case"),
]}
#: The IDs the writer is given.
OF = {identity: alias for alias, identity in answer_sources.aliases(SOURCES).items()}
M, D, S9, S12, J = (OF[identity] for identity in ("t1:advocate", "doc:1", "provision:9", "provision:12", "judgment:1"))


class Model:
    """Answers each call from a script, in order; an exception in it is raised for its call."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def context_budget(self, tier):
        return 400_000

    def structured(self, prompt, schema, tier, **kwargs):
        self.calls.append(prompt)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return ModelResult(None, deepcopy(answer), tier, "synthetic", "fixture", Usage(1, 1, 0), 0, completion=Completion.COMPLETE)


def para(text, *sources, basis=(), missing=(), **particulars):
    """A paragraph: its words, the passages it rests on, how the deponent knows it, and the particulars it states (words, passage)."""
    return {"text": text, "source_ids": list(sources), "basis": list(basis), "missing": list(missing),
            "particulars": [{"particular_id": name, "words": words, "source_id": source} for name, (words, source) in particulars.items()]}


def part(part_id, *paragraphs):
    return {"part_id": part_id, "paragraphs": list(paragraphs)}


PARTIES = part("parties", para("Asha Verma, the petitioner.", M, petitioner=("Asha Verma", M)))
DELIVERY = para("The petitioner delivered the timber on 4 March 2025.", M, basis=["knowledge"], delivered_on=("4 March 2025", M))
PRICE = para("The bill gives the price as Rs. 80,000, due on delivery.", D, basis=["record"], price=("Rs. 80,000", D))
FACTS = part("facts", DELIVERY, PRICE)
LAW = para("Section 9 of the Act gives a seller who has delivered timber a suit for its price where the buyer has not paid within thirty "
           "days of delivery, unless the parties agreed otherwise in writing. The facts are at paragraphs [[facts.1]] and [[facts.2]].",
           S9, basis=["law"])
CASE_LAW = para("In Ravi Timbers v Mohan Stores it was held that a bill that records the price and the delivery is evidence of both, unless "
                "the buyer disputed it when it was received.", J, basis=["law"])
GROUNDS = part("grounds", LAW, CASE_LAW)
RELIEF = part("relief", para("The petitioner prays for [[relief_sought]].", missing=["relief_sought"]))
DRAFT = {"parts": [PARTIES, FACTS, GROUNDS, RELIEF]}
NOTHING = {"findings": []}


def finding(part_id, paragraph, kind, said, why, *, material=True, sources=()):
    return {"part_id": part_id, "paragraph": paragraph, "kind": kind, "said": said, "why": why, "material": material,
            "source_ids": list(sources)}


def drafted(*answers, sources=SOURCES, **given):
    """A draft from a script: (the record as it opens again from what was saved, the model)."""
    model = Model(*answers)
    record = drafting.write(model, TEMPLATE, CONTEXT, sources, **given)
    saved = json.loads(json.dumps(record))
    assert drafting.validate(saved, CONTEXT, sources, templates=HELD, **{key: value for key, value in given.items() if key != "case"}) is saved
    assert saved == record, "what opens again is what was written"
    return saved, model


def sent(prompt):
    return json.loads(prompt.user)


def kinds(record):
    return [entry["kind"] for entry in record["rounds"]]


def words(record, part_id):
    return next(([one["text"] for one in item["paragraphs"]] for item in record["standing"] if item["part_id"] == part_id), None)


def page(record, part_id):
    return next(item for item in drafting.shown(record)["parts"] if item["part_id"] == part_id)


def document(record):
    """The Word file of a draft as saved: (its document before the notes for review, its notes), each as its paragraphs' words."""
    _, data = drafting.word(record, "2026-12-03T18:00:00+00:00")
    xml = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml"))
    space = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    lines = ["".join(node.text or "" for node in one.iter(space + "t")) for one in xml.iter(space + "p")]
    at = lines.index("For your review") if "For your review" in lines else len(lines)
    return lines[:at], lines[at:]


def text_of(record):
    return "\n".join(one["text"] for item in record["standing"] for one in item["paragraphs"])


# --- The order of the rounds ---------------------------------------------------------------------------------------------------

def test_a_draft_with_nothing_at_fault_is_one_writing_and_one_review():
    record, model = drafted(DRAFT, NOTHING)
    assert kinds(record) == [drafting.WRITING, drafting.REVIEW] and len(model.calls) == 2
    assert record["contract"] == drafting.CONTRACT and record["stopped"]["why"] == runner.COMPLETE and record["reviewed"]
    assert all(not one["withheld"] for item in record["standing"] for one in item["paragraphs"])
    assert drafting.TO_COMPLETE not in text_of(record)
    assert [item["found"] for item in drafting.shown(record)["parts"]] == [[]] * 6


def test_a_material_error_is_corrected_while_a_rewrite_is_left_and_the_corrected_text_is_what_reopens_and_exports():
    """AN.67 column 6: the error is found at the first review, the part is written again, and what is saved, shown and exported is
    the corrected text, its paragraphs in sequence, each category verified as it is, its references and missing particulars kept."""
    wrong = {"parts": [PARTIES, part("facts", para("The petitioner delivered the timber on 4 March 2025 and Bela Rao admits that she owes "
                                                   "the price.", M, basis=["knowledge"], delivered_on=("4 March 2025", M)), PRICE),
                       GROUNDS, RELIEF]}
    said = "Bela Rao admits that she owes the price"
    record, model = drafted(wrong, {"findings": [finding("facts", "facts.1", "adds", said, "Nothing says Bela Rao admits it.", sources=[M])]},
                            {"parts": [FACTS]}, NOTHING)
    assert kinds(record) == [drafting.WRITING, drafting.REVIEW, drafting.WRITING, drafting.REVIEW]
    assert record["rounds"][2]["asked"] == ["facts"], "only the part at fault is written again"
    told = sent(model.calls[2])["earlier_draft"]
    assert any(said in fault for item in (told if isinstance(told, list) else told.values()) for fault in item["faults"])
    assert said not in text_of(record) and "admits" not in json.dumps(record["standing"])
    lines, notes = document(record)
    assert [line.split(". ")[0] for line in lines if line[:1].isdigit()] == ["1", "2", "3", "4", "5"]
    assert "1. The petitioner delivered the timber on 4 March 2025." in lines
    assert any(line.startswith("3. Section 9") and line.endswith("The facts are at paragraphs 1 and 2.") for line in lines)
    assert words(record, "verification") == [
        "I verify that the contents of paragraphs 1 and 5 are true to my own knowledge; those of paragraph 2 are based on the records and "
        "believed by me to be true; those of paragraphs 3 and 4 are submissions of law made on legal advice. "
        "Verified at ______ on ______."]
    assert "The petitioner prays for [particular needed: the relief sought]." in lines
    assert "• Relief: the papers do not give the relief sought." in notes
    assert "• Facts, paragraph 2: Bill.txt, page 1." in notes
    # The page shows the same words the Word file gives, and its references apart from them.
    on_page = [line for item in drafting.shown(record)["parts"] for line in item["paragraphs"]]
    assert [line for line in on_page if line not in lines] == []
    assert page(record, "facts")["rests_on"] == [["your message"], ["Bill.txt, page 1"]]


def test_a_defect_that_persists_is_withheld_with_its_words_and_why_and_nothing_rests_on_it():
    """AN.67 column 6: the pair of the one above - every correction keeps the error, so the paragraph is withheld where it stands."""
    bad = para("The bill gives the price as Rs. 80,000, which Bela Rao agreed was final.", D, basis=["record"], price=("Rs. 80,000", D))
    facts = part("facts", DELIVERY, bad)
    again = {"findings": [finding("facts", "facts.2", "adds", "which Bela Rao agreed was final", "The bill says no such thing.", sources=[D])]}
    record, model = drafted({"parts": [PARTIES, facts, GROUNDS, RELIEF]}, again, {"parts": [facts]}, again)
    assert kinds(record) == [drafting.WRITING, drafting.REVIEW, drafting.WRITING] + ([drafting.REVIEW] if len(model.calls) == 4 else [])
    assert "agreed was final" not in text_of(record)
    assert words(record, "facts") == ["The petitioner delivered the timber on 4 March 2025.", drafting.WITHHELD]
    held = page(record, "facts")["withheld"]
    assert held == [{"paragraph": "paragraph 2", "words": bad["text"], "why": [
        "An independent review found that this part states what nothing given bears out (the words 'which Bela Rao agreed was final'): "
        "The bill says no such thing."]}]
    # Nothing rests on it: not the sworn statement's figure, nor the verification; a paragraph that names it says so.
    assert words(record, "sworn") == ["I, Asha Verma, am the petitioner and the price was [particular needed: the price agreed]."]
    assert "paragraph 2 " not in words(record, "verification")[0].replace("[To be completed: the verification of paragraph 2, withheld for "
                                                                          "your review]", "")
    assert "[To be completed: the verification of paragraph 2, withheld for your review]" in words(record, "verification")[0]
    assert any("refers to paragraph 2, withheld" in said for said in page(record, "grounds")["found"])
    assert page(record, "facts")["rests_on"] == [["your message"], []], "what is withheld is not shown resting on anything"
    assert not any("do not give the verification" in note for note in document(record)[1]), "that is no particular of the papers"
    # What stands on its own is kept, and the numbers run on.
    lines, notes = document(record)
    assert f"2. {drafting.WITHHELD}" in lines and any(line.startswith("3. Section 9") for line in lines)
    assert not any("agreed was final" in line for line in lines)
    assert any("agreed was final" in note and "The bill says no such thing." in note for note in notes)


def test_the_first_usable_draft_is_reviewed_at_once_with_codes_faults_standing():
    """D383's order: code's faults no longer use up the rewrites before anything has been reviewed."""
    quoting = part("grounds", para("The Act says “a seller may always recover his price at once”.", S9, basis=["law"]), CASE_LAW)
    record, model = drafted({"parts": [PARTIES, FACTS, quoting, RELIEF]},
                            {"findings": [finding("facts", "facts.1", "frames", "The petitioner delivered", "Her account, not settled.")]},
                            {"parts": [FACTS, GROUNDS]}, NOTHING)
    assert kinds(record) == [drafting.WRITING, drafting.REVIEW, drafting.WRITING, drafting.REVIEW]
    assert record["rounds"][2]["asked"] == ["facts", "grounds"], "the part code faults and the part the review faults, together"
    earlier = sent(model.calls[2])["earlier_draft"]
    assert "stand in no passage given" in json.dumps(earlier) and "Her account, not settled." in json.dumps(earlier)
    assert "document" in sent(model.calls[2])


def test_only_a_draft_with_a_part_missing_is_written_again_before_any_review_and_a_rewrite_stays_for_after_it():
    short = {"parts": [PARTIES, FACTS, RELIEF]}
    record, _ = drafted(short, {"parts": [GROUNDS]}, NOTHING)
    assert kinds(record) == [drafting.WRITING, drafting.WRITING, drafting.REVIEW]
    record, _ = drafted(short, {"parts": [part("grounds")]}, NOTHING, {"parts": [GROUNDS]}, NOTHING)
    assert kinds(record) == [drafting.WRITING, drafting.WRITING, drafting.REVIEW, drafting.WRITING, drafting.REVIEW]


def test_a_draft_is_written_again_twice_at_most_and_reviewed_three_times_at_most():
    """Each writing differs, so that only the allowance ends it."""
    def facts(n):
        return part("facts", para(f"The petitioner delivered the timber on 4 March 2025, as she swears ({'i' * n}).", M, basis=["knowledge"],
                                  delivered_on=("4 March 2025", M)), PRICE)
    again = {"findings": [finding("facts", "facts.1", "adds", "as she swears", "She has sworn nothing.")]}
    record, model = drafted({"parts": [PARTIES, facts(1), GROUNDS, RELIEF]}, again, {"parts": [facts(2)]}, again, {"parts": [facts(3)]}, again)
    assert kinds(record).count(drafting.WRITING) == 3 and kinds(record).count(drafting.REVIEW) == 3 and len(model.calls) == 6
    assert record["stopped"]["why"] == runner.BACKSTOP and words(record, "facts")[0] == drafting.WITHHELD


def test_a_draft_no_review_could_be_made_of_says_so_and_keeps_codes_withholding():
    quoting = part("grounds", para("The Act says “a seller may always recover his price at once”.", S9, basis=["law"]), CASE_LAW)
    record, _ = drafted({"parts": [PARTIES, FACTS, quoting, RELIEF]}, ModelError("down"))
    assert record["reviewed"] is False and record["stopped"]["why"] == runner.UNAVAILABLE
    assert words(record, "grounds")[0] == drafting.WITHHELD and drafting.NOT_REVIEWED == drafting.shown(record)["reviewed"]
    assert f"• {drafting.NOT_REVIEWED}" in document(record)[1]


# --- What is withheld, marked and noted ------------------------------------------------------------------------------------------

def test_a_material_omission_is_marked_where_it_goes_and_the_paragraph_stands():
    gap = {"findings": [finding("grounds", "grounds.1", "leaves_out", "", "It leaves out that nothing was agreed otherwise in writing.")]}
    record, _ = drafted(DRAFT, gap, {"parts": [GROUNDS]}, gap)
    assert words(record, "grounds")[0].endswith(drafting.TO_COMPLETE) and words(record, "grounds")[0].startswith("Section 9")
    assert any("agreed otherwise" in said for said in page(record, "grounds")["found"])
    whole = {"findings": [finding("grounds", "", "leaves_out", "", "It leaves out the interest claimed.")]}
    record, _ = drafted(DRAFT, whole, {"parts": [GROUNDS]}, whole)
    assert words(record, "grounds")[-1] == drafting.TO_COMPLETE and len(words(record, "grounds")) == 3


def test_what_the_review_calls_immaterial_stays_a_note_and_its_paragraph_stands():
    style = {"findings": [finding("grounds", "grounds.2", "frames", "it was held", "Say 'this Court held'.", material=False)]}
    record, _ = drafted(DRAFT, style, {"parts": [GROUNDS]}, style)
    assert drafting.WITHHELD not in text_of(record)
    assert any(said.startswith("Of paragraph 4:") and "this Court held" in said for said in page(record, "grounds")["found"])
    assert any(line.startswith("• Grounds: Of paragraph 4:") and "this Court held" in line for line in document(record)[1])


def test_a_finding_of_no_paragraph_that_can_be_told_withholds_its_part_and_one_whose_words_stand_in_one_only_that():
    loose = {"findings": [finding("facts", "", "contradicts", "", "The part contradicts the bill.")]}
    record, _ = drafted(DRAFT, loose, {"parts": [FACTS]}, loose)
    assert words(record, "facts") == [drafting.WITHHELD] * 2
    placed = {"findings": [finding("facts", "", "contradicts", "due on delivery", "It was due later.")]}
    record, _ = drafted(DRAFT, placed, {"parts": [FACTS]}, placed)
    assert words(record, "facts") == [DELIVERY["text"], drafting.WITHHELD]


def test_the_reviewer_is_shown_each_paragraph_with_its_number_its_passages_and_what_it_is_sworn_on():
    _, model = drafted(DRAFT, NOTHING)
    read = {item["part_id"]: item["paragraphs"] for item in sent(model.calls[1])["draft"]}
    second = read["facts"][1]
    assert second["id"] == "facts.2" and second["number"] == 2 and D in second["rests_on"] and second["sworn_on"] == ["record"]
    assert "paragraphs 1 and 2" in read["grounds"][0]["text"], "a paragraph another names is read by its number"
    assert model.calls[0].system == drafting.WRITER_V3 and model.calls[1].system == drafting.REVIEWER_V3
    for said in ("material", "its conditions and exceptions kept", "each condition met only from facts"):
        assert said in drafting.REVIEWER_V3


# --- Numbers and the verification ------------------------------------------------------------------------------------------------

def test_a_number_the_writer_puts_at_the_head_of_a_paragraph_is_taken_off_and_the_numbers_are_codes():
    """The measured defect: a writ's grounds repeated numbers 7 and 8."""
    facts = part("facts", {**DELIVERY, "text": "7. " + DELIVERY["text"]}, {**PRICE, "text": "(7) " + PRICE["text"]})
    record, _ = drafted({"parts": [PARTIES, facts, GROUNDS, RELIEF]}, NOTHING)
    assert page(record, "facts")["paragraphs"] == [f"1. {DELIVERY['text']}", f"2. {PRICE['text']}"]
    numbers = [one["number"] for item in record["standing"] for one in item["paragraphs"] if one["number"] is not None]
    assert numbers == [1, 2, 3, 4, 5]


def test_a_rewrite_that_adds_a_paragraph_moves_every_number_and_reference_with_it():
    gap = {"findings": [finding("facts", "", "leaves_out", "", "It leaves out that she was never paid.")]}
    paid = para("She was never paid.", M, basis=["knowledge"])
    record, _ = drafted(DRAFT, gap, {"parts": [part("facts", DELIVERY, PRICE, paid)]}, NOTHING)
    assert page(record, "grounds")["paragraphs"][0].startswith("4. Section 9")
    assert "paragraphs 1 and 2" in words(record, "grounds")[0]
    assert "paragraphs 1, 3 and 6 are true to my own knowledge" in words(record, "verification")[0]


def test_a_reference_to_a_paragraph_that_is_not_there_is_found_and_never_guessed():
    stray = part("grounds", {**LAW, "text": LAW["text"].replace("[[facts.2]]", "[[facts.9]]")}, CASE_LAW)
    record, model = drafted({"parts": [PARTIES, FACTS, stray, RELIEF]}, NOTHING, {"parts": [GROUNDS]}, NOTHING)
    assert "facts.9" in json.dumps(sent(model.calls[2])["earlier_draft"])
    assert "paragraphs 1 and 2" in words(record, "grounds")[0]


def test_each_paragraph_is_verified_by_what_it_rests_on_and_one_nothing_shows_is_marked_as_needed():
    facts = part("facts", {**DELIVERY, "basis": ["information"]}, {**PRICE, "basis": ["not_given"]})
    grounds = part("grounds", {**LAW, "basis": ["law", "record"]}, CASE_LAW)
    record, _ = drafted({"parts": [PARTIES, facts, grounds, RELIEF]}, NOTHING)
    said = words(record, "verification")[0]
    for basis, numbers in (("knowledge", "the contents of paragraph 5"), ("record", "those, in part, of paragraph 3"),
                           ("information", "those of paragraph 1"), ("law", "those of paragraph 4 and, in part, of paragraph 3")):
        assert f"{numbers} are {drafting.BASES[basis]}" in said
    assert "[particular needed: how the deponent knows what paragraph 2 states]" in said
    record, _ = drafted(DRAFT, NOTHING)
    assert "particular needed" not in words(record, "verification")[0] and "in part" not in words(record, "verification")[0]
    partly = part("facts", {**DELIVERY, "basis": ["knowledge", "not_given"]}, PRICE)
    record, _ = drafted({"parts": [PARTIES, partly, GROUNDS, RELIEF]}, NOTHING)
    assert "particular needed" not in words(record, "verification")[0] and "paragraphs 1 and 5 are true to my own" in words(record, "verification")[0]


def test_a_review_that_names_a_passage_by_its_id_is_told_to_the_advocate_by_what_the_passage_is():
    """The measured defect (D390): "J1 says that ..." in the Word file's notes."""
    why = f"{J} says otherwise, and {M} gives none of it ({S9}; Ex.{S9})."
    for material in (True, False):
        found = {"findings": [finding("facts", "facts.2", "contradicts", PRICE["text"], why, material=material)]}
        record, _ = drafted(DRAFT, found, {"parts": [FACTS]}, found)
        told = page(record, "facts")["withheld"][0]["why"] if material else page(record, "facts")["found"]
        assert any("Ravi Timbers v Mohan Stores, para 14 says otherwise, and your message gives none of it (Section 9 of The Invented Timber "
                   f"Act, 1950; Ex.{S9})." in said for said in told), told
        assert any("Ravi Timbers v Mohan Stores, para 14 says otherwise" in line for line in document(record)[1])
    record, _ = drafted(DRAFT, {"findings": [finding("no such part", "", "adds", "", f"{J} is not followed.")]})
    assert drafting.shown(record)["beside"] == ["The review also said: Ravi Timbers v Mohan Stores, para 14 is not followed."]
    assert any("para 14 is not followed" in line for line in document(record)[1])


def test_what_the_review_finds_of_a_verification_is_marked_and_noted_and_the_verification_never_withheld():
    """The measured defect (D390): a verification, which code composes, withheld whole on a finding no writing could mend."""
    for kind, at in (("contradicts", "verification.1"), ("adds", ""), ("leaves_out", "")):
        found = {"findings": [finding("verification", at, kind, "", "It verifies a paragraph on the wrong ground.")]}
        record, model = drafted(DRAFT, found)
        assert len(model.calls) == 2, "no writing mends what code composes"
        (said,) = words(record, "verification")
        assert said.startswith("I verify that the contents of") and said.endswith(drafting.TO_CHECK) and drafting.WITHHELD not in text_of(record)
        assert any("on the wrong ground" in note for note in page(record, "verification")["found"])
        assert not any("on the wrong ground" in line for line in document(record)[0]) and any("on the wrong ground" in line for line in document(record)[1])
    held = {"findings": [finding("sworn", "", "contradicts", "", "The price was otherwise.")]}
    record, _ = drafted(DRAFT, held)
    assert words(record, "sworn") == [drafting.WITHHELD], "other set wording is withheld as it was"


def test_a_paragraph_that_does_not_say_what_it_is_sworn_on_is_written_again():
    bare = part("facts", {**DELIVERY, "basis": []}, PRICE)
    record, model = drafted({"parts": [PARTIES, bare, GROUNDS, RELIEF]}, NOTHING, {"parts": [FACTS]}, NOTHING)
    assert "what it rests on for the person swearing" in json.dumps(sent(model.calls[2])["earlier_draft"])
    assert "knowledge" in record["standing"][1]["paragraphs"][0]["basis"]


# --- What a paragraph quotes, names and cites ------------------------------------------------------------------------------------

def found_of(paragraph, *, sources=SOURCES, limits=None):
    given = draft_checks.Given(sources, answer_sources.aliases(sources), limits, drafting._template_words(TEMPLATE), in_words=drafting._indian)
    return [(one["said"], one["withholds"]) for one in draft_checks.found(1, paragraph, given)]


@pytest.mark.parametrize("paragraph, says, withholds", [
    (para("The bill says “the price shall never be disputed”.", D), "stand in no passage given", True),
    (para("The Act speaks of “a seller who has delivered timber”.", D), f"stands in {S9}", False),
    (para("Section 14 of the Invented Timber Act, 1950 bars the claim.", S9), "nothing given is or names", True),
    (para("Section 14 of the Invented Timber Act, 1950 bars the claim.", J), "nothing given is or names", True),
    (para("Section 12 of the Invented Timber Act, 1950 allows a set-off.", S9), "which no passage it cites is or names", False),
    (para("In Ravi Timbers v Mohan Stores, (2004) 9 SCC 5, a bill is evidence.", J), "which no given source gives", True),
    (para("Kamala Textiles v Nirmal Traders settles it.", J), "which nothing given names", True),
    (para("A bill is evidence of the price and the delivery.", J), "does not name the judgment", False),
    (para("The petitioner is owed Rs. 91,500."), "cites no passage and states figures", True),
])
def test_what_a_paragraph_says_is_tied_to_the_passages_it_rests_on(paragraph, says, withholds):
    found = found_of(paragraph)
    assert any(says in said and held is withholds for said, held in found), found


@pytest.mark.parametrize("paragraph", [
    para("The Act speaks of “a seller who has delivered timber ... where the buyer has not paid”.", S9),
    para("She was the petitioner's “friend”.", M),
    para("Under section 9 a seller may sue for the price.", S9),
    para("The petition lies under section 9 of the Invented Timber Act, 1950.", D),
    para("In Ravi Timbers v. Mohan Stores, (1999) 3 SCC 77, a bill is evidence.", J),
    para("Asha Verma v Bela Rao is the cause.", D),
    para("As Ravi Timbers shows, a bill is evidence.", J),
    para("The petitioner prays for such relief as this Court thinks fit."),
])
def test_what_stands_as_it_is_written_is_not_found(paragraph):
    assert found_of(paragraph) == []


def test_a_date_or_a_particular_given_nowhere_is_withheld_if_no_rewrite_mends_it():
    dated = part("facts", para("The petitioner delivered the timber on 9 March 2025.", M, basis=["knowledge"],
                               delivered_on=("9 March 2025", M)), PRICE)
    record, _ = drafted({"parts": [PARTIES, dated, GROUNDS, RELIEF]}, NOTHING, {"parts": [dated]}, *([NOTHING] * 2))
    assert words(record, "facts") == [drafting.WITHHELD, PRICE["text"]]
    assert "9 March 2025" not in text_of(record)
    assert any("Neither stated nor marked as missing: delivered_on" in one["said"] for one in record["rounds"][0]["faults"]["facts"])
    late = part("facts", DELIVERY, {**PRICE, "text": PRICE["text"][:-1] + " and sent on 9 March 2025."})
    record, _ = drafted({"parts": [PARTIES, late, GROUNDS, RELIEF]}, NOTHING, {"parts": [late]}, *([NOTHING] * 2))
    assert words(record, "facts") == [DELIVERY["text"], drafting.WITHHELD] and "9 March" not in text_of(record)
    assert any("a date nothing given gives" in why for why in page(record, "facts")["withheld"][0]["why"])


def test_what_is_given_and_only_not_cited_stays_with_a_note_where_no_rewrite_mends_it():
    uncited = part("grounds", LAW, para("A bill that records the price and the delivery is evidence of both, unless the buyer disputed it "
                                        "when it was received.", J, basis=["law"]))
    record, _ = drafted({"parts": [PARTIES, FACTS, uncited, RELIEF]}, NOTHING, {"parts": [uncited]}, NOTHING)
    assert drafting.WITHHELD not in text_of(record)
    assert any("without naming it" in said for said in page(record, "grounds")["found"])


# --- References, and what opens again --------------------------------------------------------------------------------------------

def test_every_paragraph_carries_what_it_rests_on_in_words_into_the_page_and_the_word_notes():
    record, _ = drafted(DRAFT, NOTHING)
    rests = {item["part_id"]: item["rests_on"] for item in drafting.shown(record)["parts"]}
    assert rests["facts"] == [["your message"], ["Bill.txt, page 1"]]
    assert rests["parties"] == [["your message"]] and rests["relief"] == [[]]
    assert rests["grounds"][0] == ["Section 9 of The Invented Timber Act, 1950"] and rests["grounds"][1] == ["Ravi Timbers v Mohan Stores, para 14"]
    _, notes = document(record)
    at = notes.index("What each paragraph rests on")
    assert "• Parties: your message." in notes[at:]
    assert "• Grounds, paragraph 4: Ravi Timbers v Mohan Stores, para 14." in notes[at:]
    assert not any(alias in line.split() for line in notes for alias in OF.values()), "no ID the advocate cannot read"
    several = {**SOURCES, "t2:advocate": row("t2:advocate", "account", None, None, "She was never paid a rupee.", source_id="t2:advocate")}
    assert drafting._label(several["t2:advocate"], ["t1:advocate", "t2:advocate"]) == "your message 2"


def _set(record, *path, to):
    for key in path[:-1]:
        record = record[key]
    record[path[-1]] = to


@pytest.mark.parametrize("path, to", [
    (("standing", 1, "paragraphs", 0, "text"), "The petitioner delivered nothing."),
    (("standing", 1, "paragraphs", 0, "number"), 8),
    (("standing", 1, "paragraphs", 1, "rests_on"), []),
    (("standing", 5, "paragraphs", 0, "text"), "I verify that all of it is true to my own knowledge."),
    (("standing", 1, "paragraphs", 1, "withheld"), ["because"]),
    (("parts", 1, "paragraphs", 0, "basis"), ["record"]),
    (("rounds", 1, "findings", "facts"), [{"part_id": "facts", "kind": "adds", "said": "", "why": "x", "source_ids": [], "material": True, "at": 1}]),
    (("contract",), "core_draft_v2"),
])
def test_a_saved_draft_changed_after_it_was_saved_is_not_read(path, to):
    record, _ = drafted(DRAFT, NOTHING)
    _set(record, *path, to=to)
    with pytest.raises((ValueError, KeyError)):
        drafting.validate(record, CONTEXT, SOURCES, templates=HELD)


def test_a_change_asked_for_keeps_the_rules_its_draft_was_written_by(monkeypatch):
    plain = {"id": "invented_note", "version": 1, "title": "Note", "law": {"act": ACT, "sections": ["9"]},
             "parts": [{"id": "facts", "title": "Facts", "for": "State the facts.", "particulars": []}]}
    asked = {**CONTEXT, "added": [{"source_id": "t2:advocate", "turn_id": "t2", "speaker": "advocate",
                                   "record_role": "original_account", "text": "Change the facts."}]}
    sources = {**SOURCES, "t2:advocate": row("t2:advocate", "account", None, None, "Change the facts.", source_id="t2:advocate")}
    old = {"parts": [{"part_id": "facts", "paragraphs": [{"text": "She delivered it.", "source_ids": [M], "particulars": [], "missing": []}]}]}
    for contract in drafting.CONTRACTS:
        monkeypatch.setattr(drafting, "CONTRACT", contract)
        first = drafting.write(Model(old, NOTHING), plain, CONTEXT, SOURCES)
        monkeypatch.setattr(drafting, "CONTRACT", "core_draft_v3")
        later = drafting.change(Model(old, NOTHING), first, asked, sources, parts=["facts"], asked_in="t2:advocate")
        assert first["contract"] == later["contract"] == contract and ("standing" in later) is (contract != drafting.V2)
        assert drafting.validate(later, asked, sources, templates={("invented_note", 1): plain}, earlier=first) is later


# --- The held templates -----------------------------------------------------------------------------------------------------------

#: Each held document whose numbers are code's now, with the version it revises.
REVISED = [(drafting.TELANGANA_WRIT_V1, drafting.TELANGANA_WRIT_V2), (drafting.TELANGANA_WRIT_COUNTER_V1, drafting.TELANGANA_WRIT_COUNTER_V2),
           (drafting.DELHI_CIVIL_WRIT_V2, drafting.DELHI_CIVIL_WRIT_V3),
           (drafting.DELHI_CIVIL_WRIT_COUNTER_V1, drafting.DELHI_CIVIL_WRIT_COUNTER_V2),
           (drafting.CPC_80_NOTICE_V1, drafting.CPC_80_NOTICE_V2), (drafting.NI_138_REPLY_V1, drafting.NI_138_REPLY_V2)]


@pytest.mark.parametrize("before, now", REVISED)
def test_a_new_version_numbers_its_paragraphs_by_code_and_the_earlier_stays_held(before, now):
    assert drafting.TEMPLATES[(before["id"], before["version"])] == before and now["version"] == before["version"] + 1
    assert next(held for held in drafting.held() if held["id"] == now["id"])["version"] == now["version"]
    drafting.check_template(now)
    numbered = [item for item in now["parts"] if "numbered" in item]
    assert numbered and not any("numbered paragraph" in item["for"] or "consecutively numbered" in item["for"]
                                for item in numbered if "wording" not in item), "the writer is not asked for numbers code gives"
    assert not any("numbered" in item for item in before["parts"])
    assert "verif" not in " ".join(item["for"] for item in now["parts"] if "wording" not in item).casefold() or not now.get("computed")


def test_every_part_a_sworn_document_verifies_is_counted_in_the_series_its_verification_speaks_of():
    """Set wording counted with them says what it rests on; what opens, prays, signs or attests is in no series."""
    numbered = {now["id"]: [(item["id"], item["numbered"]) for item in now["parts"] if "numbered" in item] for _, now in REVISED}
    affidavit = ["affidavit_capacity", "affidavit_facts", "affidavit_right", "affidavit_law_impugned", "affidavit_remedy",
                 "affidavit_previous", "affidavit_grounds", "affidavit_interim"]
    assert numbered == {
        "telangana_high_court_writ_petition": [("parties", "petition"), *((name, "affidavit") for name in affidavit)],
        "telangana_high_court_writ_counter_affidavit": [(name, "counter") for name in
                                                        ("capacity", "denial", "preliminary", "facts", "merits")],
        "delhi_high_court_civil_writ": [*((name, "petition") for name in ("facts", "maintainability", "grounds", "previous")),
                                        *((name, "affidavit") for name in
                                          ("affidavit_declarations", "affidavit_basis", "affidavit_annexures"))],
        "delhi_high_court_civil_writ_counter_affidavit": [(name, "counter") for name in
                                                          ("declarations", "preliminary", "facts", "merits")],
        "cpc_section_80_notice": [("cause_of_action", "notice")], "ni_138_reply_by_drawer": [("position", "reply")]}
    for _, now in REVISED:
        for how in now.get("computed", {}).values():
            for item in now["parts"]:
                if how["as"] == "verified_paragraphs" and item.get("numbered") == how["from"] and "wording" in item:
                    assert item.get("basis"), f"{now['id']}: {item['id']}"


def test_every_particular_of_an_earlier_version_is_still_a_particular_or_composed_by_code():
    """Nothing the earlier version asked for goes unasked, but what a verification used to be told by the writer."""
    composed = {"knowledge_basis", "verification_place", "verification_date", "verified_knowledge", "verified_information", "verified_records",
                "verified_law", "knowledge_paragraphs", "information_paragraphs", "record_paragraphs", "legal_paragraphs", "verification_basis"}
    lost = {}
    for before, now in REVISED:
        ids = [{item["id"] for part_ in template["parts"] for item in part_["particulars"]} for template in (before, now)]
        left = ids[0] - ids[1] - composed
        if left:
            lost[now["id"]] = sorted(left)
    assert lost == {}


# --- The dispute's case -------------------------------------------------------------------------------------------------------------

SHOWN_CASE = {"elements": [{"element": "The timber was delivered", "law": [{"words": "A seller who has delivered timber", "title": ACT,
                                                                           "locator": "Section 9", "found": True}],
                           "proves": "the seller", "status": "alleged", "why": "Only her own account says so."}],
              "to_get": [{"what": "the delivery note", "from_whom": "Asha Verma", "why": "It would show delivery."}],
              "other_side": [{"relies_on": "a defect", "law": None, "answer": "None was notified."}]}


def test_the_writer_and_the_reviewer_are_given_the_disputes_checked_case():
    _, model = drafted(DRAFT, NOTHING, case=SHOWN_CASE)
    for prompt in model.calls:
        account = sent(prompt)["case_account"]
        assert account["the_law_requires"] == [{"requirement": "The timber was delivered", "law": [
            {"words": "A seller who has delivered timber", "of": f"{ACT} Section 9"}], "who_proves": "the seller", "papers": "alleged",
            "why": "Only her own account says so."}]
        assert account["to_get"][0]["what"] == "the delivery note" and account["other_side"][0]["answer"] == "None was notified."
    _, model = drafted(DRAFT, NOTHING)
    assert all("case_account" not in sent(prompt) for prompt in model.calls)


@pytest.mark.parametrize("name, dispute", [("D2", "D2"), (turn.stepwise.WHOLE, "D2")])
def test_a_stops_draft_and_its_change_are_given_the_case_of_their_own_dispute(monkeypatch, name, dispute):
    given = []
    part_ = {"which": "part"}
    cases = {"1": {"dispute_id": dispute, "contract": "kept"}}
    if name != turn.stepwise.WHOLE:
        cases = {"0": {"dispute_id": "D1", "contract": "other"}, **cases}
    kept = {"parts": {name: part_}, "drafts": {}, "cases": cases, "limits": None}
    monkeypatch.setattr(turn.stepwise, "part_of", lambda state, asked: state["parts"].get(asked))
    monkeypatch.setattr(turn.answer_sources, "build", lambda context, part: {"built": part})
    monkeypatch.setattr(case_gathered, "shown_saved", lambda case, context, part, sources: {"shown": case["contract"], "of": part})
    monkeypatch.setattr(drafting, "rests_on", lambda part: [TEMPLATE])
    monkeypatch.setattr(drafting, "write", lambda *args, **more: given.append(more["case"]) or {"written": True})
    monkeypatch.setattr(drafting, "change", lambda *args, **more: given.append(more["case"]) or {"changed": True})
    with pytest.raises(turn.stepwise.Waiting):
        turn._draft(None, {}, kept, name, None, lambda stage: None)
    kept["drafts"] = {name: [{"change": None}]}
    with pytest.raises(turn.stepwise.Waiting):
        turn._redraft(None, {}, kept, name, {"parts": ["facts"], "asked_in": "t2:advocate"}, None, lambda stage: None)
    assert given == [{"shown": "kept", "of": part_}] * 2
    kept["cases"] = {}
    kept["drafts"] = {}
    with pytest.raises(turn.stepwise.Waiting):
        turn._draft(None, {}, kept, name, None, lambda stage: None)
    assert given[-1] is None


# --- What the first paid draft on this code showed (D387) -------------------------------------------------------------------------

def test_a_particulars_words_stand_in_its_source_and_the_paragraph_says_it_in_its_own():
    """The measured defect: thirteen faults of a first writing were paragraphs that said a particular in the document's own words."""
    said = part("facts", {**DELIVERY, "text": "I state that the said timber was delivered by me on 04.03.2025 (Fourth March)."},
                {**PRICE, "text": "The price, as the bill records, is Rs. 80000/- (Rupees Eighty Thousand only)."})
    record, model = drafted({"parts": [PARTIES, said, GROUNDS, RELIEF]}, NOTHING)
    assert len(model.calls) == 2 and record["stopped"]["why"] == runner.COMPLETE
    assert words(record, "sworn") == ["I, Asha Verma, am the petitioner and the price was Rs. 80,000."], "set wording takes the source's words"
    read = {item["part_id"]: item["paragraphs"] for item in sent(model.calls[1])["draft"]}
    assert read["sworn"][0]["text"] == words(record, "sworn")[0], "and the reviewer reads it so"


def test_a_draft_of_the_rules_before_keeps_the_rule_that_a_paragraph_says_a_particulars_own_words(monkeypatch):
    """P46: what set wording a saved v2 draft was composed with is what it is composed with when it opens."""
    plain = {"id": "invented_note", "version": 1, "title": "Note", "law": {"act": ACT, "sections": ["9"]},
             "parts": [{"id": "facts", "title": "Facts", "for": "State the facts.", "particulars": [{"id": "price", "said": "the price agreed"}]},
                       {"id": "sworn", "title": "Sworn", "for": "Set wording.", "particulars": [], "wording": ["The price was [[price]]."]}]}
    said = {"parts": [{"part_id": "facts", "paragraphs": [{"text": "It was sold for eighty thousand rupees.", "source_ids": [D], "missing": [],
                                                           "particulars": [{"particular_id": "price", "words": "Rs. 80,000", "source_id": D}]}]}]}
    monkeypatch.setattr(drafting, "CONTRACT", drafting.V2)
    record = drafting.write(Model(said, said, said, NOTHING), plain, CONTEXT, SOURCES)
    assert record["parts"][1]["paragraphs"][0]["text"] == "The price was [[price]]."
    assert drafting.validate(record, CONTEXT, SOURCES, templates={("invented_note", 1): plain}) is record


@pytest.mark.parametrize("text, left", [
    ("The bill gives the price as Rs. 80,000.", None),
    ("The bill gives the price as Rs. 80000/-, or 0.8 lakhs, or 80 and 1 (one) more.", "80"),
    ("The price is Rs. 91,500 and a further 2.5 lakhs.", "91,500, 2.5 lakhs"),
    ("He has thirty (30) days, that is Seven (7).", None),
    ("It was delivered on 4th March, 2025.", None),
    ("The bill, Ex. P-2 and Annexure B 14, gives the price.", None),
    ("Section 9 speaks at para 14, reported in (1999) 3 SCC 77.", None),
    ("It is 45 days since.", "45"),
])
def test_a_figure_nothing_given_gives_in_digits_or_in_words_is_told_and_noted_and_never_withheld(text, left):
    found = [one for one in found_of(para(text, D, S9, J)) if "nothing given gives" in one[0]]
    if left is None:
        assert found == []
    else:
        assert found == [(f"Paragraph 1 states {left}, which nothing given gives: state the figure as what is given gives it, or say what "
                          "it is worked out from.", False)]


def test_a_figure_the_template_or_a_time_limit_gives_is_given_and_one_of_a_paragraph_that_cites_nothing_is_found_once():
    assert found_of(para("Form 31 is used.", D)) and found_of(para("The time is 45 days.", D))
    assert found_of(para("The time is 45 days.", D), limits=[{"limit": "45 days from the bill"}]) == []
    given = draft_checks.Given(SOURCES, answer_sources.aliases(SOURCES), None, "Form 31", in_words=drafting._indian)
    assert draft_checks.found(1, para("Form 31 is used.", D), given) == []
    assert len(found_of(para("The petitioner is owed Rs. 91,500."))) == 1


def test_a_wrong_sum_is_told_to_the_writer_and_left_standing_with_a_note_where_no_rewrite_mends_it():
    wrong = part("facts", DELIVERY, {**PRICE, "text": "The bill gives the price as Rs. 91,500, due on delivery."})
    record, model = drafted({"parts": [PARTIES, wrong, GROUNDS, RELIEF]}, NOTHING, {"parts": [wrong]}, NOTHING)
    assert "states 91,500, which nothing given gives" in json.dumps(sent(model.calls[2])["earlier_draft"])
    assert words(record, "facts")[1].startswith("The bill gives the price as Rs. 91,500")
    assert any("a figure nothing given gives: 91,500" in said for said in page(record, "facts")["found"])
    worded = part("grounds", {**LAW, "text": LAW["text"].replace("thirty days", "thirty (30) days")}, CASE_LAW)
    assert drafted({"parts": [PARTIES, FACTS, worded, RELIEF]}, NOTHING)[0]["stopped"]["why"] == runner.COMPLETE
    mended, _ = drafted({"parts": [PARTIES, wrong, GROUNDS, RELIEF]}, NOTHING, {"parts": [FACTS]}, NOTHING)
    assert mended["stopped"]["why"] == runner.COMPLETE and page(mended, "facts")["found"] == []


def test_a_passage_given_as_a_particular_need_not_be_repeated_in_its_paragraph():
    """The measured defect (D388): nine faults of two rewrites, all false, on grounds whose particular was the passage they rest on."""
    ground = para("The bill records the delivery.", J, D, basis=["record"], price=("Bill of 4 March 2025 to Bela Rao for timber: Rs. 80,000", D))
    record, model = drafted({"parts": [PARTIES, part("facts", DELIVERY, {**ground, "source_ids": [D]}), GROUNDS, RELIEF]}, NOTHING)
    assert len(model.calls) == 2 and record["stopped"]["why"] == runner.COMPLETE


def test_the_bookkeeping_of_a_writing_is_settled_by_code():
    marked = part("relief", {**RELIEF["paragraphs"][0], "missing": []})
    listed = part("facts", {**DELIVERY, "missing": ["price"]}, PRICE)
    other = part("parties", {**PARTIES["paragraphs"][0], "source_ids": [], "particulars": [
        *PARTIES["paragraphs"][0]["particulars"], {"particular_id": "price", "words": "Rs. 80,000", "source_id": D}]})
    record, model = drafted({"parts": [other, listed, GROUNDS, marked]}, NOTHING)
    assert len(model.calls) == 2 and record["stopped"]["why"] == runner.COMPLETE
    taken = {item["part_id"]: item["paragraphs"][0] for item in record["rounds"][0]["proposal"]["parts"]}
    assert taken["relief"]["missing"] == ["relief_sought"] and taken["facts"]["missing"] == []
    assert taken["parties"]["source_ids"] == [D] and [one["particular_id"] for one in taken["parties"]["particulars"]] == ["petitioner"]
    assert page(record, "parties")["rests_on"] == [["Bill.txt, page 1", "your message"]]
    unlisted = part("relief", {**RELIEF["paragraphs"][0], "missing": [],
                               "particulars": [{"particular_id": "relief_sought", "words": "[[relief_sought]]", "source_id": ""}]})
    record, model = drafted({"parts": [PARTIES, FACTS, GROUNDS, unlisted]}, NOTHING)
    assert len(model.calls) == 2, "a mark restated as a particular is the missing one it is"
    neither = part("facts", DELIVERY, {**PRICE, "particulars": [], "missing": ["price"]})
    record, model = drafted({"parts": [PARTIES, neither, GROUNDS, RELIEF]}, NOTHING, {"parts": [FACTS]}, NOTHING)
    assert "Neither stated nor marked as missing: price" in json.dumps(sent(model.calls[2])["earlier_draft"])
    stray = part("facts", {**DELIVERY, "text": DELIVERY["text"] + " [[relief_sought]]"}, PRICE)
    record, model = drafted({"parts": [PARTIES, stray, GROUNDS, RELIEF]}, NOTHING, {"parts": [FACTS]}, NOTHING)
    assert "not a particular of this part" in json.dumps(sent(model.calls[2])["earlier_draft"])


def test_a_conflicting_or_unowned_marker_is_withheld_with_its_paragraph_and_cannot_feed_set_wording():
    bad = {**PRICE, "text": PRICE["text"] + " Price: [[price]]. Other matter: [[relief_sought]]."}
    candidate = {"parts": [PARTIES, part("facts", DELIVERY, bad), GROUNDS, RELIEF]}
    record, model = drafted(candidate, NOTHING, ModelError("rewrite unavailable"))

    faults = sent(model.calls[-1])["earlier_draft"][0]["faults"]
    assert any("not a particular of this part" in fault for fault in faults)
    assert any("marks a source-backed particular as missing" in fault for fault in faults)
    assert words(record, "facts") == [DELIVERY["text"], drafting.WITHHELD]
    assert words(record, "sworn") == ["I, Asha Verma, am the petitioner and the price was [particular needed: the price agreed]."]
    assert words(record, "relief") == ["The petitioner prays for [particular needed: the relief sought]."]
    lines, _ = document(record)
    assert not any("Other matter" in line for line in lines)


def test_figure_check_excludes_whole_calendar_date_spans_and_still_detects_an_unowned_figure():
    dates = "The agreement was signed on 4 August 2026 and delivered on 24 August 2026."
    sources = {"doc:1": row("doc:1", "document", "Agreement", "page 1", dates)}
    offered = answer_sources.aliases(sources)
    paragraph = para(dates, next(iter(offered)))
    exact = draft_checks.Given(sources, offered, [], "", exact_date_spans=True)
    legacy = draft_checks.Given(sources, offered, [], "")

    assert draft_checks.found(1, paragraph, exact) == []
    assert [fault["plain"] for fault in draft_checks.found(1, paragraph, legacy)] == [
        "it states a figure nothing given gives: 2"]
    unrelated = {**paragraph, "text": dates + " The delivery contained 17 items."}
    assert [fault["plain"] for fault in draft_checks.found(1, unrelated, exact)] == [
        "it states a figure nothing given gives: 17"]


def test_a_rewrite_can_remove_a_conflicting_marker_without_losing_a_case_fact():
    bad = {**DELIVERY, "text": DELIVERY["text"] + " Price: [[price]]."}
    record, model = drafted({"parts": [PARTIES, part("facts", bad, PRICE), GROUNDS, RELIEF]},
                            NOTHING, {"parts": [FACTS]}, NOTHING)
    faults = sent(model.calls[2])["earlier_draft"][0]["faults"]
    assert any("Paragraph 1 marks a source-backed particular as missing" in fault for fault in faults)
    assert record["stopped"]["why"] == runner.COMPLETE and record["reviewed"]
    assert words(record, "facts") == [DELIVERY["text"], PRICE["text"]]
    assert "the price was Rs. 80,000." in words(record, "sworn")[0]


def test_v3_keeps_the_previous_disposition_of_the_same_markers(monkeypatch):
    monkeypatch.setattr(drafting, "CONTRACT", drafting.V3)
    old = {**PRICE, "text": PRICE["text"] + " Price: [[price]]. Other matter: [[relief_sought]]."}
    saved, _ = drafted({"parts": [PARTIES, part("facts", DELIVERY, old), GROUNDS, RELIEF]},
                       NOTHING, ModelError("rewrite unavailable"))
    monkeypatch.setattr(drafting, "CONTRACT", drafting.V4)
    assert drafting.validate(saved, CONTEXT, SOURCES, templates=HELD) == saved
    assert "Other matter: [particular needed: the relief sought]." in words(saved, "facts")[1]


def test_a_part_written_again_is_shown_what_was_corrected_in_it_before():
    """The measured defect (D388): a part rewritten for a later fault put back what the first review had had taken out of it."""
    first = {"findings": [finding("facts", "facts.1", "adds", DELIVERY["text"], "Nothing says who delivered it.", sources=[M])]}
    once = part("facts", {**DELIVERY, "text": "She says she delivered the timber on 4 March 2025."}, PRICE)
    later = {"findings": [finding("facts", "facts.2", "frames", PRICE["text"], "The bill is the seller's own.", sources=[D])]}
    record, model = drafted(DRAFT, first, {"parts": [once]}, later, {"parts": [part("facts", once["paragraphs"][0], {
        **PRICE, "text": "Her own bill gives the price as Rs. 80,000, due on delivery."})]}, NOTHING)
    (second,), (third,) = sent(model.calls[2])["earlier_draft"], sent(model.calls[4])["earlier_draft"]
    assert "corrected_before" not in second and "Nothing says who delivered it." in second["faults"][0]
    assert len(third["corrected_before"]) == 1 and "Nothing says who delivered it." in third["corrected_before"][0]
    assert "The bill is the seller's own." in third["faults"][0] and not any("who delivered it" in said for said in third["faults"])
    assert "A person knows who they are, and what they themselves did or did not do." in drafting.WRITER_V3
    assert "corrected_before" in drafting.WRITER_V3 and "corrected_before" not in drafting.WRITER


def test_a_bracket_of_nothing_but_the_passages_cited_is_taken_out_of_a_paragraph():
    shown = part("facts", {**DELIVERY, "text": f"The petitioner delivered the timber on 4 March 2025 ({M})."},
                 {**PRICE, "text": f"The bill [{D}] gives the price as Rs. 80,000, due on delivery (see {D})."})
    record, model = drafted({"parts": [PARTIES, shown, GROUNDS, RELIEF]}, NOTHING)
    assert words(record, "facts") == [DELIVERY["text"], PRICE["text"]] and len(model.calls) == 2
    both = para(f"Delivered on 4 March 2025 at Rs. 80,000 ({M}, {D} and {M}).", M, D)
    assert draft_checks.without_ids(both) == "Delivered on 4 March 2025 at Rs. 80,000."
    named = para(f"The price is Rs. 80,000 ({D}).", price=("Rs. 80,000", D))
    assert draft_checks.without_ids(named) == "The price is Rs. 80,000."
    other = para(f"The bill (Bill No. 9) is for timber ({S12}) and [[price]].", D)
    assert draft_checks.without_ids(other) == other["text"], "only brackets of the paragraph's own passages"


def test_a_passages_id_left_in_the_words_is_told_to_the_writer_and_noted():
    said = part("grounds", LAW, {**CASE_LAW, "text": CASE_LAW["text"][:-1] + f", and {J} is applied."})
    record, model = drafted({"parts": [PARTIES, FACTS, said, RELIEF]}, NOTHING, {"parts": [said]}, NOTHING)
    assert f"says {J} in its words" in json.dumps(sent(model.calls[2])["earlier_draft"])
    assert any("an ID of NM's" in note for note in page(record, "grounds")["found"]) and drafting.WITHHELD not in text_of(record)
    assert found_of(para(f"The bill is marked Ex.{S9}, Ex. {S9} and Annexure {S9}.", D)) == []
    assert found_of(para(f"The bill is at {S9}/9 and No.{S9}.", D)) == []
    theirs = {**SOURCES, "doc:1": {**SOURCES["doc:1"], "text": SOURCES["doc:1"]["text"] + f" Plot {S9}."}}
    assert found_of(para(f"Plot {S9} is the yard.", D), sources=theirs) == [], "a word of the papers is theirs"
    assert found_of(para(f"Plot {S9} is the yard.", D))


@pytest.mark.parametrize("text, reads", [
    ("The facts are at paragraphs [[facts.1]] and [[facts.2]].", "The facts are at paragraphs 1 and 2."),
    ("See [[facts.1]] and [[facts.2]].", "See paragraphs 1 and 2."),
    ("As [[facts.2]] shows, it was billed.", "As paragraph 2 shows, it was billed."),
    ("[[facts.1]] is repeated.", "Paragraph 1 is repeated."),
    ("It was sold. [[facts.1]], [[facts.2]], and [[grounds.1]] say so.", "It was sold. Paragraphs 1, 2, and 3 say so."),
    ("See para. [[facts.1]] and, for the law, [[grounds.1]].", "See para. 1 and, for the law, paragraph 3."),
    ("See Paras [[facts.1]] to [[grounds.1]].", "See Paras 1 to 3."),
    ("See [[facts.9]].", "See [paragraph to be identified]."),
    ("The relief is [[relief_sought]].", "The relief is [particular needed: the relief sought]."),
])
def test_another_paragraph_is_referred_to_as_a_paragraph(text, reads):
    numbers = {("facts", 1): 1, ("facts", 2): 2, ("grounds", 1): 3}
    assert drafting._rendered(TEMPLATE, numbers)(text) == reads


def test_the_reviewer_reads_what_the_review_before_found_and_the_first_review_is_told_of_none():
    fault = {"findings": [finding("facts", "facts.1", "adds", DELIVERY["text"], "Nothing says who delivered it.", sources=[M])]}
    again = part("facts", {**DELIVERY, "text": "The petitioner says she delivered the timber on 4 March 2025."}, PRICE)
    record, model = drafted(DRAFT, fault, {"parts": [again]}, NOTHING)
    assert "found_before" not in sent(model.calls[1])
    (told,) = sent(model.calls[3])["found_before"]
    assert told["part_id"] == "facts" and "Nothing says who delivered it." in told["found"][0] and "paragraph 1 of this part" in told["found"][0]
    assert record["stopped"]["why"] == runner.COMPLETE
    for prompt, says in ((drafting.WRITER_V3, "that person's own account, which they will confirm before they swear"),
                         (drafting.REVIEWER_V3, "that it does what that review asked")):
        assert says in prompt
    assert "write those words into the paragraph as they stand" not in drafting.WRITER_V3
    assert "write those words into the paragraph as they stand" in drafting.WRITER, "a draft of v2 is written by v2's rules"


def test_a_change_is_reviewed_knowing_what_the_draft_before_was_found_at_fault_for():
    fault = {"findings": [finding("relief", "", "leaves_out", "", "It leaves out the interest claimed.", material=False)]}
    record, _ = drafted(DRAFT, fault, {"parts": [RELIEF]})
    later = {**CONTEXT, "added": [{"source_id": "t2:advocate", "turn_id": "t2", "speaker": "advocate",
                                   "record_role": "original_account", "text": "Say the bill was unpaid."}]}
    sources = {**SOURCES, "t2:advocate": row("t2:advocate", "account", None, None, "Say the bill was unpaid.", source_id="t2:advocate")}
    model = Model({"parts": [part("facts", DELIVERY, {**PRICE, "text": PRICE["text"] + " The bill was unpaid."})]}, NOTHING)
    drafting._run(model, TEMPLATE, later, sources, None, drafting._begun(TEMPLATE, record, {"parts": ["facts"]}, record["contract"]),
                  {"parts": ["facts"], "asked_in": "t2:advocate"})
    assert [one["part_id"] for one in sent(model.calls[1])["found_before"]] == ["relief"]
