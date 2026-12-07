"""Plan AN.67, piece 23d5 (owner decisions D331, D309) through the HTTP API: a request in the advocate's message to draft a document -
marked as drafting by the understanding of the message, which is not read again for it - is a deliverable of its own. One small
call reads which held document it asks for and for which disputes; in a run that writes and finishes, after the answer is written,
the document is drafted for each of those disputes whose research rests on it (code's check), as a stop's draft is, and saved with
the answer. What is not drafted is said in code's words beneath the answer; the answer stands. Done alone drafts nothing new.
Offline: the scripted served application, an invented matter; no paid call, not browser QA."""
import io
import json
import zipfile
from copy import deepcopy
from xml.etree import ElementTree

import pytest

from nm.core_engine import drafting, turn
from nm.core_engine.conversation import chat_matter_id
from nm.shared.budget_contracts import Completion
from nm.shared.model_port import ModelResult, ProviderUnavailable, Usage
from tests.guided import ACTS_FOR, intake
from tests.served_application import OWNER
from tests.test_core_answer_sections import Scripted, scripted_answers
from tests.test_drafting_at_a_stop import drafting_answers, held_law, in_form
from tests.test_guided_intake import CHAT, go, held

WORDS = f"{ACTS_FOR} The cheque came back unpaid. Draft the demand notice."
BODY = {"message": WORDS, "turn_id": "turn-1", "steps": "interactive"}
DRAFTS = f"/api/chats/{CHAT}/turns/turn-1/drafts"
NOTICE = drafting.NI_138_V1
LAW = "section 138 of the Negotiable Instruments Act, 1881"
RECOVERY = "private_contractual_payment_demand"


def _result(data, tier):
    return ModelResult(None, deepcopy(data), tier, "synthetic", "fixture", Usage(1, 1, 0), 0, completion=Completion.COMPLETE)


def test_independent_template_selection_binds_the_original_instruction():
    original = {"conversation": [], "latest": {"source_id": "t1:advocate", "text": WORDS}}

    class Model:
        def __init__(self):
            self.replies = [WORDS.replace("demand notice", "petition"), "Draft the demand notice."]

        def context_budget(self, tier):
            return 100_000

        def structured(self, prompt, schema, tier, **kwargs):
            supplied = json.loads(prompt.user)
            assert supplied["original"] == original
            return _result({"document": NOTICE["id"], "disputes": [], "quote": self.replies.pop(0)}, tier)

    model = Model()
    assert drafting.asked_for(model, [], [], original=original) == {"template": NOTICE, "disputes": []}
    assert not model.replies


def asking(served, *, readings=({"document": NOTICE["id"], "disputes": []},), section="138", way="specific", request=True,
           fail=(), facts="A cheque returned unpaid."):
    """The served application for a message asking for the notice: its understanding marks the request as drafting (request), the
    scripted search returns the held law with the section given, the drafting calls are answered (a writing that marks every
    particular, a review that finds nothing) and the reading of the request answers from readings in turn (an exception raises).
    fail: operations that fail. Returns (the operations called, in order; what each reading of the request was sent)."""
    scripted_answers(served, Scripted())
    held_law(served, section)
    drafting_answers(served)
    served.model.way, served.model.way_reading = way, "Answer the message straight through."
    calls, sent, first, left = [], [], served.model.structured, list(readings)

    def structured(prompt, schema, tier, **kwargs):
        calls.append(prompt.operation)
        if prompt.operation in fail:
            raise ProviderUnavailable("Synthetic provider outage")
        if prompt.operation == "core_understanding":
            latest = json.loads(prompt.user)["latest"]["text"]
            return _result({"courtesies": [], "restrictions": [],
                            "information": [{"quote": latest, "meaning": facts, "context": [],
                                             "unresolved": []}],
                            "requests": [{"quote": latest, "meaning": "The advocate asks for the demand notice to be drafted.",
                                          "context": [], "unresolved": [], "requested_work": "drafting",
                                          "desired_result": "A draft of the demand notice."}] if request else []}, tier)
        if prompt.operation == drafting.ASKED_OPERATION:
            sent.append(json.loads(prompt.user))
            reading = left.pop(0) if len(left) > 1 else left[0]
            if isinstance(reading, Exception):
                raise reading
            return _result(reading, tier)
        return first(prompt, schema, tier, **kwargs)
    served.model.structured = structured
    return calls, sent


def saved(served):
    return turn.saved_rows(served.store.load(chat_matter_id(OWNER, CHAT)), OWNER)[-1]["activities"]


def shown(served):
    (answer,) = served.client.get(f"/api/chats/{CHAT}").json()["turns"]
    return answer


def answered(served):
    reply = served.client.post("/api/turn", json=BODY)
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    return saved(served)


def test_a_draft_asked_in_a_message_worked_straight_through_is_written_after_the_answer_for_each_dispute_it_fits(served):
    calls, sent = asking(served)
    activity = answered(served)
    # Read once, after the answer is written: the request as the understanding marked it, the disputes, the documents held.
    (asked,) = sent
    assert asked["asked"] == [{"words": WORDS, "meaning": "The advocate asks for the demand notice to be drafted.",
                               "wanted": "A draft of the demand notice."}]
    assert [(dispute["id"], dispute["name"]) for dispute in asked["disputes"]] == [("D1", "Dispute 1"), ("D2", "Dispute 2")]
    assert asked["disputes"][0]["legal_questions"] == ["Which rule governs point 1 of dispute 1?"]
    assert asked["documents_we_hold"][0] == {"id": NOTICE["id"], "title": NOTICE["title"], "rests_on": LAW}
    assert {entry["id"] for entry in asked["documents_we_hold"]} == {template["id"] for template in drafting.held()}
    assert calls.count("core_understanding") == 1, "the message is not read again for the request"
    at = calls.index(drafting.ASKED_OPERATION)
    assert at > max(index for index, operation in enumerate(calls) if operation.startswith("core_response_"))
    # Each dispute the request fits, since it names none: written and reviewed, as a stop's draft is.
    assert calls[at + 1:] == [drafting.OPERATION, drafting.REVIEW_OPERATION] * 2
    assert sorted(activity["drafts"]) == ["D1", "D2"] and "drafts_said" not in activity
    assert all(len(versions) == 1 and versions[0]["template"] == NOTICE for versions in activity["drafts"].values())
    assert turn.known_activity(activity)
    # Shown beneath the answer, from the history and as the page asks for an answer just given.
    answer = shown(served)
    assert [draft["dispute"] for draft in answer["drafts"]] == ["D1", "D2"] and "drafts_said" not in answer
    assert served.client.get(DRAFTS).json() == {"drafts": answer["drafts"]}


def test_a_draft_asked_for_one_dispute_is_written_for_that_dispute_alone(served):
    calls, _ = asking(served, readings=({"document": NOTICE["id"], "disputes": ["D2"]},))
    activity = answered(served)
    assert list(activity["drafts"]) == ["D2"] and "drafts_said" not in activity
    assert calls.count(drafting.OPERATION) == 1


def test_a_private_payment_notice_uses_the_selected_template_and_keeps_unknown_particulars_open(served):
    words = ACTS_FOR + " The buyer still owes INR 20,000 on the confirmed invoice. Draft a private payment demand."
    calls, _ = asking(served, readings=({"document": RECOVERY, "disputes": ["D1"]},), facts="An unpaid invoice.")
    for row in served.app.legal_search.inner.collections["provision"].rows.values():
        row["act_name"], row["section_number"] = "The Indian Contract Act, 1872", "37"
    configured = served.model.structured

    def write_notice(prompt, schema, tier, **kwargs):
        if prompt.operation != drafting.OPERATION:
            return configured(prompt, schema, tier, **kwargs)
        calls.append(prompt.operation)
        payload = json.loads(prompt.user)
        document = payload["document"]
        expected = [part for part in document["parts"] if "set_wording" not in part and "used_only_when" not in part]
        parts = [{"part_id": part["part_id"], "paragraphs": [{
            "text": " ".join("[[" + item["id"] + "]]" for item in part["particulars"]),
            "source_ids": [], "particulars": [], "missing": [item["id"] for item in part["particulars"]],
        }]} for part in expected]
        account = next(part["paragraphs"][0] for part in parts if part["part_id"] == "account")
        source = payload["original_context"]["latest"]["source_id"]
        account["text"] = "The amount claimed is INR 20,000. [[default_details]]"
        account["source_ids"] = [source]
        account["particulars"] = [{"particular_id": "amount_due", "source_id": source, "words": "INR 20,000"}]
        account["missing"] = ["default_details"]
        return _result({"parts": parts}, tier)

    served.model.structured = write_notice
    reply = served.client.post("/api/turn", json={**BODY, "message": words})
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    activity = saved(served)
    assert list(activity.get("drafts", {})) == ["D1"]
    record, = activity["drafts"]["D1"]
    assert record["template"] == drafting.PRIVATE_PAYMENT_V2, "the version held: its set wording in legal language (D364)"
    assert calls.count(drafting.OPERATION) == calls.count(drafting.REVIEW_OPERATION) == 1
    view, = shown(served)["drafts"]
    assert view["title"] == record["template"]["title"]
    parts = {part["part_id"]: part["paragraphs"] for part in view["parts"]}
    assert "interest" not in parts and "reply_terms" not in parts
    assert "INR 20,000" in " ".join(parts["demand_amount"])
    assert "particular needed" in " ".join(parts["parties"])
    download = served.client.get(f"{DRAFTS}/D1/1.docx")
    assert download.status_code == 200 and download.content.startswith(b"PK")


def test_the_private_payment_notice_requires_the_matching_instrument(served):
    calls, _ = asking(served, section="37", readings=({"document": RECOVERY, "disputes": ["D1"]},))
    activity = answered(served)
    assert drafting.OPERATION not in calls and "drafts" not in activity
    assert "Indian Contract Act, 1872" in activity["drafts_said"][0]


WRIT = drafting.DELHI_CIVIL_WRIT_V3  # the version held (D356): the petition, then its supporting affidavit
WRIT_LAW = "Article 226 of the Constitution of India, 1950"
WRIT_ASKED = f"{ACTS_FOR} The licensing authority cancelled the licence without a hearing. Draft a civil writ petition under Article 226"
#: Plan AN.69 (D317): code's words where the request does not name the court the petition's template is for.
NO_COURT = f"{WRIT['title']}: not drafted - your request does not name the High Court of Delhi, the court this template is for."


def writ_asked(served, article="226", document=WRIT["id"]):
    """asking, for a message asking for a writ's document (the petition, or the counter-affidavit), on the Constitution's Article
    given (document_asked), keyed as the held library keys it: by its bare number (D365)."""
    return document_asked(served, document, "The Constitution of India, 1950", article,
                          facts="The licence was cancelled without a hearing.")


def document_asked(served, document, act, section, facts):
    """asking, for a message asking for a held document: the reading of the request chooses it for the first dispute, the held law
    the scripted search returns is the Act and section given, and the writing marks every particular of each part it is sent where
    it goes - the invented matter gives none."""
    calls, sent = asking(served, readings=({"document": document, "disputes": ["D1"]},), facts=facts)
    for row in served.app.legal_search.inner.collections["provision"].rows.values():
        row["act_name"], row["section_number"] = act, section
    configured = served.model.structured

    def structured(prompt, schema, tier, **kwargs):
        if prompt.operation != drafting.OPERATION:
            return configured(prompt, schema, tier, **kwargs)
        calls.append(prompt.operation)
        document = json.loads(prompt.user)["document"]
        return _result(in_form({"parts": [{"part_id": part["part_id"], "paragraphs": [{
            "text": " ".join("[[" + item["id"] + "]]" for item in part["particulars"]) + ".", "source_ids": [],
            "particulars": [], "missing": [item["id"] for item in part["particulars"]]}]}
            for part in document["parts"] if "set_wording" not in part and "used_only_when" not in part]}, schema), tier)
    served.model.structured = structured
    return calls, sent


def test_a_writ_petition_asked_for_the_court_it_names_is_drafted_on_its_researched_article_in_that_courts_layout(served):
    calls, _ = writ_asked(served)
    reply = served.client.post("/api/turn", json={**BODY, "message": WRIT_ASKED + " for the Delhi High Court."})
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    activity = saved(served)
    assert list(activity.get("drafts", {})) == ["D1"] and "drafts_said" not in activity, activity.get("drafts_said")
    record, = activity["drafts"]["D1"]
    assert record["template"] == WRIT and record["stopped"]["why"] == "complete"
    assert next(held for held in drafting.held() if held["id"] == WRIT["id"]) is WRIT and turn.known_activity(activity)
    # The supporting affidavit follows the petition in the same draft (D356); what the papers do not give - here, how the deponent
    # knows what the petition says - is a particular needed, never supplied (code composes it from the petition's paragraphs, D383).
    parts = {part["part_id"]: part for part in record["parts"]}
    assert list(parts)[-8:] == ["affidavit_court", "affidavit_deponent", "affidavit_declarations", "affidavit_basis",
                                "affidavit_annexures", "affidavit_signature", "affidavit_verification", "verification_signature"]
    assert parts["affidavit_basis"]["paragraphs"][0]["text"] == ("That, of the accompanying writ petition, [particular needed: how the "
                                                                 "deponent knows what paragraphs 1 to 4 state].")
    # No call of its own: the reading of the request once, then one writing and one review, as any held document.
    assert calls.count(drafting.ASKED_OPERATION) == 1
    assert calls.count(drafting.OPERATION) == calls.count(drafting.REVIEW_OPERATION) == 1
    view, = shown(served)["drafts"]
    assert view["title"] == WRIT["title"] and "drafts_said" not in shown(served)
    # Its Word file is set as the court's practice direction sets a pleading: A4, Times New Roman 14, 1.5 lines, its margins.
    download = served.client.get(f"{DRAFTS}/D1/1.docx")
    assert download.status_code == 200 and download.content.startswith(b"PK")
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    attr = "{" + ns["w"] + "}"
    margins, size = root.find(".//w:pgMar", ns), root.find(".//w:pgSz", ns)
    assert [size.get(attr + key) for key in ("w", "h")] == ["11906", "16838"]
    assert [margins.get(attr + key) for key in ("left", "right", "top", "bottom")] == ["2268", "2268", "1134", "1134"]
    assert {font.get(attr + "ascii") for font in root.iter(attr + "rFonts")} == {"Times New Roman"}
    assert {size.get(attr + "val") for size in root.iter(attr + "sz")} == {"28"}
    assert {spacing.get(attr + "line") for spacing in root.iter(attr + "spacing")} == {"360"}
    # The affidavit begins a page of its own: its first heading, and that alone, is set to begin a page - no paragraph is added
    # for the break, which at the foot of a full page would leave a blank one (seen rendered, 29 Nov 2026).
    starts = [paragraph for paragraph in root.iter(attr + "p")
              if paragraph.find(f"{attr}pPr/{attr}pageBreakBefore") is not None]
    assert ["".join(text.text for text in paragraph.iter(attr + "t")) for paragraph in starts] == ["Affidavit: cause title"]
    assert not [br for br in root.iter(attr + "br") if br.get(attr + "type") == "page"]


@pytest.mark.parametrize("court", ["", " for the Allahabad High Court"], ids=["no court named", "another court named"])
def test_a_writ_petition_whose_request_does_not_name_its_court_is_not_drafted_and_says_so(served, court):
    calls, _ = writ_asked(served)
    reply = served.client.post("/api/turn", json={**BODY, "message": WRIT_ASKED + court + "."})
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    activity = saved(served)
    assert drafting.OPERATION not in calls and "drafts" not in activity
    assert activity["drafts_said"] == [NO_COURT] and turn.known_activity(activity)
    assert shown(served)["drafts_said"] == [NO_COURT]


COUNTER = drafting.DELHI_CIVIL_WRIT_COUNTER_V2


def test_a_counter_affidavit_asked_for_the_court_it_names_is_drafted_with_its_own_requirements_in_that_courts_layout(served):
    """Plan AN.70, D358: asked for the High Court of Delhi on a dispute whose research chose Article 226, the respondent's
    counter-affidavit is drafted from its own template - the respondent's instructions marked as needed where the papers do not
    give them, never supplied - and its Word file is set as the court's practice direction sets a pleading."""
    calls, _ = writ_asked(served, document=COUNTER["id"])
    words = (f"{ACTS_FOR} We act for the licensing authority, the second respondent. Draft our counter-affidavit to the writ "
             "petition in the Delhi High Court.")
    reply = served.client.post("/api/turn", json={**BODY, "message": words})
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    activity = saved(served)
    assert list(activity.get("drafts", {})) == ["D1"] and "drafts_said" not in activity, activity.get("drafts_said")
    record, = activity["drafts"]["D1"]
    assert record["template"] == COUNTER and turn.known_activity(activity)
    assert calls.count(drafting.OPERATION) == calls.count(drafting.REVIEW_OPERATION) == 1
    parts = {part["part_id"]: part for part in record["parts"]}
    assert "[[respondent_instructions]]" in parts["merits"]["paragraphs"][0]["text"]
    view, = shown(served)["drafts"]
    assert view["title"] == COUNTER["title"]
    download = served.client.get(f"{DRAFTS}/D1/1.docx")
    assert download.status_code == 200 and download.content.startswith(b"PK")
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    margins = root.find(f".//{w}pgMar")
    assert [margins.get(w + key) for key in ("left", "right", "top", "bottom")] == ["2268", "2268", "1134", "1134"]
    assert {font.get(w + "ascii") for font in root.iter(w + "rFonts")} == {"Times New Roman"}


def test_a_counter_affidavit_whose_request_names_no_court_is_not_drafted_and_says_so(served):
    calls, _ = writ_asked(served, document=COUNTER["id"])
    reply = served.client.post("/api/turn", json={**BODY, "message": f"{ACTS_FOR} Draft our counter-affidavit to the petition."})
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    activity = saved(served)
    assert drafting.OPERATION not in calls and "drafts" not in activity
    assert activity["drafts_said"] == [f"{COUNTER['title']}: not drafted - your request does not name the High Court of Delhi, "
                                       "the court this template is for."]


NOTICE_80 = drafting.CPC_80_NOTICE_V2


def test_a_section_80_notice_asked_for_is_drafted_from_its_template_where_the_research_chose_section_80(served):
    """Plan AN.71, D359-D360: a type drafted only when asked - asked for, on a dispute whose research chose section 80 of the Code
    of Civil Procedure, it is drafted from its own template, what the papers do not give marked as needed."""
    calls, _ = document_asked(served, NOTICE_80["id"], "The Code of Civil Procedure, 1908", "80",
                              facts="The municipal corporation withheld the contractor's final bill.")
    words = f"{ACTS_FOR} Draft the section 80 notice to the State Government before we sue for the withheld bill."
    reply = served.client.post("/api/turn", json={**BODY, "message": words})
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    activity = saved(served)
    assert list(activity.get("drafts", {})) == ["D1"] and "drafts_said" not in activity, activity.get("drafts_said")
    record, = activity["drafts"]["D1"]
    assert record["template"] == NOTICE_80 and turn.known_activity(activity)
    assert calls.count(drafting.OPERATION) == calls.count(drafting.REVIEW_OPERATION) == 1
    parts = {part["part_id"]: part for part in record["parts"]}
    assert "[[plaintiff]]" in parts["sender"]["paragraphs"][0]["text"]
    view, = shown(served)["drafts"]
    assert view["title"] == NOTICE_80["title"]
    assert served.client.get(f"{DRAFTS}/D1/1.docx").content.startswith(b"PK")


def test_a_section_106_notice_asked_for_is_drafted_without_claiming_rent_it_was_not_asked_to(served):
    """Plan AN.71, D360 (2): asked for on a dispute whose research chose section 106 of the Transfer of Property Act, the notice to
    quit is drafted from its template; the part claiming rent or other sums, used only when asked and supported, is left out."""
    notice = drafting.TPA_106_NOTICE_V1
    calls, _ = document_asked(served, notice["id"], "The Transfer of Property Act, 1882", "106",
                              facts="A monthly tenancy of a shop the client wants back.")
    reply = served.client.post("/api/turn", json={**BODY, "message": f"{ACTS_FOR} Draft the notice to quit for the shop."})
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    activity = saved(served)
    assert list(activity.get("drafts", {})) == ["D1"] and "drafts_said" not in activity, activity.get("drafts_said")
    record, = activity["drafts"]["D1"]
    assert record["template"] == notice and turn.known_activity(activity)
    view, = shown(served)["drafts"]
    shown_parts = [part["part_id"] for part in view["parts"]]
    assert "arrears" not in shown_parts and "termination" in shown_parts and "possession" in shown_parts


def test_the_drawers_reply_asked_for_is_drafted_from_its_own_template_not_the_demand_notice(served):
    """Plan AN.71, D360 (3): asked for a reply to the cheque-dishonour notice on a dispute whose research chose section 138 - the
    law the payee's demand notice also rests on - NM drafts the drawer's reply from its own template, not the notice."""
    reply = drafting.NI_138_REPLY_V2
    calls, _ = document_asked(served, reply["id"], "The Negotiable Instruments Act, 1881", "138",
                              facts="Our client, the drawer, received a demand notice for a cheque given as security.")
    words = f"{ACTS_FOR} We act for the drawer. Draft a reply to the section 138 notice our client received."
    answer = served.client.post("/api/turn", json={**BODY, "message": words})
    assert answer.status_code == 200 and answer.json()["committed"] == "committed", answer.text
    activity = saved(served)
    assert list(activity.get("drafts", {})) == ["D1"] and "drafts_said" not in activity, activity.get("drafts_said")
    record, = activity["drafts"]["D1"]
    assert record["template"] == reply and turn.known_activity(activity)
    parts = {part["part_id"]: part for part in record["parts"]}
    assert "[[drawer_instructions]]" in parts["position"]["paragraphs"][0]["text"]
    view, = shown(served)["drafts"]
    assert "payment" not in [part["part_id"] for part in view["parts"]], "no payment part where none was instructed"


def test_a_writ_petition_asked_for_the_telangana_high_court_is_drafted_in_its_forms_with_its_affidavit(served):
    """Plan AN.69, D362: asked for the Telangana High Court on a dispute whose research chose Article 226, the writ petition is
    drafted from the Telangana template - the petition, then its affidavit on a page of its own - and no other court's layout
    is put on its Word file."""
    writ = drafting.TELANGANA_WRIT_V2
    calls, _ = writ_asked(served, document=writ["id"])
    words = (f"{ACTS_FOR} The licensing authority cancelled the licence without a hearing. Draft a writ petition under "
             "Article 226 in the Telangana High Court.")
    reply = served.client.post("/api/turn", json={**BODY, "message": words})
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    activity = saved(served)
    assert list(activity.get("drafts", {})) == ["D1"] and "drafts_said" not in activity, activity.get("drafts_said")
    record, = activity["drafts"]["D1"]
    assert record["template"] == writ and turn.known_activity(activity)
    assert calls.count(drafting.OPERATION) == calls.count(drafting.REVIEW_OPERATION) == 1
    view, = shown(served)["drafts"]
    shown_parts = [part["part_id"] for part in view["parts"]]
    assert "affidavit_law_impugned" not in shown_parts and "affidavit_interim" not in shown_parts, "used only when asked"
    assert shown_parts.index("prayer") < shown_parts.index("affidavit_court") < shown_parts.index("affidavit_verification")
    download = served.client.get(f"{DRAFTS}/D1/1.docx")
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    starts = [paragraph for paragraph in root.iter(w + "p") if paragraph.find(f"{w}pPr/{w}pageBreakBefore") is not None]
    assert ["".join(text.text for text in paragraph.iter(w + "t")) for paragraph in starts] == ["Affidavit: cause title"]
    assert root.find(f".//{w}pgMar").get(w + "left") != "2268", "the Delhi layout is not put on a Telangana petition"


def test_a_counter_affidavit_asked_for_the_telangana_high_court_is_drafted_from_its_own_template(served):
    """Plan AN.70, D363: asked for the respondent's counter-affidavit in the Telangana High Court on Article 226, it is drafted from
    the Telangana counter-affidavit - not the Delhi one - with the respondent's instructions marked as needed where not given."""
    counter = drafting.TELANGANA_WRIT_COUNTER_V2
    calls, _ = writ_asked(served, document=counter["id"])
    words = (f"{ACTS_FOR} We act for the second respondent, the licensing authority. Draft our counter-affidavit to the writ "
             "petition in the High Court for the State of Telangana.")
    reply = served.client.post("/api/turn", json={**BODY, "message": words})
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    activity = saved(served)
    assert list(activity.get("drafts", {})) == ["D1"] and "drafts_said" not in activity, activity.get("drafts_said")
    record, = activity["drafts"]["D1"]
    assert record["template"] == counter and turn.known_activity(activity)
    parts = {part["part_id"]: part for part in record["parts"]}
    assert "[[respondent_instructions]]" in parts["merits"]["paragraphs"][0]["text"]
    view, = shown(served)["drafts"]
    assert view["title"] == counter["title"]


def test_a_writ_petition_rests_on_article_226_being_among_the_law_its_dispute_researched(served):
    calls, _ = writ_asked(served, article="227")
    reply = served.client.post("/api/turn", json={**BODY, "message": WRIT_ASKED + " for the Delhi High Court."})
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    activity = saved(served)
    assert drafting.OPERATION not in calls and "drafts" not in activity
    assert activity["drafts_said"] == [f"{WRIT['title']} (Dispute 1): not drafted - it rests on {WRIT_LAW}, which is not among "
                                       "the law NM's research relied on for that dispute."]


def test_research_that_did_not_rely_on_the_section_drafts_nothing_and_says_so(served):
    calls, _ = asking(served, section="5")
    activity = answered(served)
    said = [f"{NOTICE['title']}: not drafted - it rests on {LAW}, which is not among the law NM's research relied on."]
    assert "drafts" not in activity and activity["drafts_said"] == said and drafting.OPERATION not in calls
    assert turn.known_activity(activity)
    assert shown(served)["drafts"] == [] and shown(served)["drafts_said"] == said
    assert served.client.get(DRAFTS).json() == {"drafts": [], "said": said}


def test_a_named_dispute_whose_research_did_not_rely_on_the_section_is_said_by_name(served):
    asking(served, section="5", readings=({"document": NOTICE["id"], "disputes": ["D1"]},))
    assert answered(served)["drafts_said"] == [
        f"{NOTICE['title']} (Dispute 1): not drafted - it rests on {LAW}, which is not among the law NM's research relied on for "
        "that dispute."]


def test_a_document_nm_holds_no_template_for_is_said_with_those_it_holds(served):
    calls, _ = asking(served, readings=({"document": "none", "disputes": []},))
    activity = answered(served)
    assert "drafts" not in activity and drafting.OPERATION not in calls
    names = "; ".join(template["title"] for template in drafting.held())
    assert activity["drafts_said"] == [turn.NO_DRAFT_HELD.format(held=names)]


def test_a_reading_that_cannot_be_admitted_is_asked_once_more_then_said_not_told(served):
    calls, sent = asking(served, readings=({"document": "plaint", "disputes": []},
                                           {"document": NOTICE["id"], "disputes": ["D1", "D1"]}))
    activity = answered(served)
    assert calls.count(drafting.ASKED_OPERATION) == 2 and drafting.OPERATION not in calls
    assert sent[1]["your_last_answer"] == {"document": "plaint", "disputes": []}
    allowed = ", ".join([*(template["id"] for template in drafting.held()), "none"])
    assert sent[1]["why_it_cannot_be_taken"] == f"document must be one of: {allowed}"
    assert activity["drafts_said"] == [turn.NO_DRAFT_TOLD] and "drafts" not in activity
    # Admitted on the second asking, it is drafted.
    for wrong in ({"document": NOTICE["id"], "disputes": ["D9"]}, {"document": NOTICE["id"]}, None, []):
        assert drafting._asked_refused(wrong, {NOTICE["id"]: NOTICE}, ["D1", "D2"]), wrong
    assert drafting._asked_refused({"document": "none", "disputes": ["D2"]}, {NOTICE["id"]: NOTICE}, ["D1", "D2"]) is None


def test_a_reading_or_a_draft_that_cannot_be_made_leaves_the_answer_standing(served):
    calls, _ = asking(served, readings=(ProviderUnavailable("Synthetic provider outage"),))
    activity = answered(served)
    assert activity["drafts_said"] == [turn.NO_DRAFT_TOLD] and drafting.OPERATION not in calls
    assert activity["sections"] and turn.known_activity(activity)


def test_a_draft_whose_writer_cannot_be_asked_is_said_and_the_others_stand(served):
    asking(served, fail=(drafting.OPERATION,))
    activity = answered(served)
    assert "drafts" not in activity
    assert activity["drafts_said"] == [f"{NOTICE['title']} (Dispute {n}): the draft could not be written just now; the answer "
                                       "stands." for n in (1, 2)]


def test_a_specific_explanation_request_does_not_create_a_document(served):
    calls, _ = asking(served, request=False, readings=({"document": "not_requested", "disputes": [], "quote": None},))
    result = served.client.post("/api/turn", json={**BODY, "message":
        "The client mentioned a possible demand notice. Explain what would need to be shown."})
    assert result.status_code == 200, result.text
    activity = saved(served)
    assert calls.count(drafting.ASKED_OPERATION) == 1 and drafting.OPERATION not in calls
    assert "drafts" not in activity and "drafts_said" not in activity


def test_a_missed_drafting_label_does_not_drop_the_requested_editable_document(served):
    writ = drafting.TELANGANA_WRIT_V2
    instruction = "Prepare a writ petition in the High Court for the State of Telangana with its supporting affidavit."
    calls, _ = asking(served, request=False, section="226",
                      readings=({"document": writ["id"], "disputes": ["D1"], "quote": instruction},))
    for row in served.app.legal_search.inner.collections["provision"].rows.values():
        row["act_name"] = writ["law"]["act"]
    reply = served.client.post("/api/turn", json={**BODY, "message":
        f"{ACTS_FOR} The authority cancelled the licence. {instruction} Explain the strongest objection separately."})
    assert reply.status_code == 200, reply.text
    activity = saved(served)
    assert activity["sections"] and set(activity["drafts"]) == {"D1"}
    assert activity["drafts"]["D1"][0]["template"] == writ
    assert calls.count(drafting.ASKED_OPERATION) == 1
    assert served.client.get(f"{DRAFTS}/D1/1.docx").status_code == 200


def test_a_recovered_draft_without_a_held_template_has_a_saved_reason(served):
    instruction = "Prepare the requested probate petition."
    calls, _ = asking(served, request=False, readings=({"document": "none", "disputes": [], "quote": instruction},))
    reply = served.client.post("/api/turn", json={**BODY, "message": f"{ACTS_FOR} {instruction}"})
    assert reply.status_code == 200, reply.text
    activity = saved(served)
    assert activity["sections"] and not activity.get("drafts")
    assert "holds no template" in activity["drafts_said"][0]
    assert shown(served)["drafts_said"] == activity["drafts_said"]
    assert calls.count(drafting.ASKED_OPERATION) == 1


def test_step_by_step_done_drafts_nothing_new_and_end_to_end_at_a_stop_drafts_what_was_asked(served):
    calls, _ = asking(served, way="steps")
    reply = served.client.post("/api/turn", json=BODY)
    assert reply.status_code == 409 and reply.json()["detail"]["code"] == "waiting", reply.text
    intake(served.client, CHAT)
    assert go(served, "research", ["D1"]).json()["detail"]["code"] == "waiting"
    assert go(served, "write", ["D1"]).json()["detail"]["code"] == "waiting"
    # The stop offers the draft (23d2); asked for there, it is written and kept.
    assert go(served, "draft", ["D1"]).json()["detail"]["code"] == "waiting"
    (first,) = held(served)["steps"]["drafts"]["D1"]
    assert drafting.ASKED_OPERATION not in calls, "a step-by-step stop reads no request"
    # End to end: the rest written and finished; the request then drafts the dispute not yet drafted, the stop's draft kept.
    assert go(served, "end_to_end").status_code == 200
    activity = saved(served)
    assert calls.count(drafting.ASKED_OPERATION) == 1
    assert activity["drafts"]["D1"] == [first] and len(activity["drafts"]["D2"]) == 1 and turn.known_activity(activity)


@pytest.mark.parametrize("disputes", [["D1"], []], ids=["the dispute named", "none named"])
def test_another_document_asked_for_a_drafted_dispute_is_said_not_passed_over(served, disputes):
    """D366 (30 Nov 2026): the stop drafted the demand notice for the first dispute; the message
    then asks for the drawer's reply, which rests on the same research. That dispute keeps its
    draft and the request is said, never passed over; a request naming no dispute drafts the
    others it fits."""
    reply = drafting.NI_138_REPLY_V2
    calls, _ = asking(served, readings=({"document": reply["id"], "disputes": disputes},),
                      way="steps")
    assert served.client.post("/api/turn", json=BODY).json()["detail"]["code"] == "waiting"
    intake(served.client, CHAT)
    assert go(served, "research", ["D1"]).json()["detail"]["code"] == "waiting"
    assert go(served, "write", ["D1"]).json()["detail"]["code"] == "waiting"
    assert go(served, "draft", ["D1"]).json()["detail"]["code"] == "waiting"
    (first,) = held(served)["steps"]["drafts"]["D1"]
    assert go(served, "end_to_end").status_code == 200
    activity = saved(served)
    assert activity["drafts"]["D1"] == [first] and first["template"]["id"] == NOTICE["id"]
    (said,) = activity["drafts_said"]
    assert said.startswith(f"{reply['title']} (") and "not drafted" in said, said
    assert f"already holds a draft of {NOTICE['title']} for that dispute" in said, said
    assert "ask for this document in a new message" in said
    assert said in shown(served)["drafts_said"]
    others = {name: versions[-1]["template"]["id"] for name, versions in activity["drafts"].items()}
    assert others == ({"D1": NOTICE["id"]} if disputes else {"D1": NOTICE["id"], "D2": reply["id"]})
    assert turn.known_activity(activity)


def test_done_at_a_stop_drafts_nothing_the_message_asked(served):
    calls, _ = asking(served, way="steps")
    assert served.client.post("/api/turn", json=BODY).json()["detail"]["code"] == "waiting"
    intake(served.client, CHAT)
    assert go(served, "research", ["D1"]).json()["detail"]["code"] == "waiting"
    assert go(served, "write", ["D1"]).json()["detail"]["code"] == "waiting"
    assert go(served, "done").status_code == 200
    activity = saved(served)
    assert drafting.ASKED_OPERATION not in calls and "drafts" not in activity and "drafts_said" not in activity


def test_the_saved_form_admits_the_words_only_with_the_current_version():
    from nm.core_engine import understanding
    units = [{"kind": "request", "requested_work": "drafting", "source": {"text": "Draft it."}, "meaning": "A draft.",
              "desired_result": "The draft."},
             {"kind": "request", "requested_work": "research", "source": {"text": "Find the law."}, "meaning": "Research.",
              "desired_result": "The law."},
             {"kind": "information", "requested_work": None, "source": {"text": "A cheque."}, "meaning": "A fact.",
              "desired_result": None}]
    assert drafting.asked_drafting({"contract": understanding.CONTRACT, "units": units}) == [
        {"words": "Draft it.", "meaning": "A draft.", "wanted": "The draft."}]
    assert drafting.asked_drafting(None) == [] and drafting.asked_drafting({"units": []}) == []
    fields = {name: None for name in turn._SECTIONED_FIELDS}
    current = {**fields, "contract": turn.CONTRACT, "rendering_contract": turn._RENDERINGS[turn.CONTRACT]}
    assert turn.known_activity({**current, "drafts_said": ["Said."]})
    assert turn.known_activity({**current, "drafts": {}, "drafts_said": ["Said."]})
    assert not turn.known_activity({**current, "drafts_said": ["Said."], "other": 1})
    earlier = next(version for version in turn.SECTIONED if version != turn.CONTRACT)
    assert not turn.known_activity({**fields, "contract": earlier, "rendering_contract": turn._RENDERINGS[earlier],
                                    "drafts_said": ["Said."]})
