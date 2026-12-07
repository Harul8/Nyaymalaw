"""Plan AN.62, step 1 (D370): when an answer is withheld whole, or a conversation is too long to work on, nothing NM worked out is kept
(G-CORE) and what the advocate sent is never lost: the message, its files, what steered it and what they added stay beside the
conversation with why, exactly as sent, across a reopen. Continue is offered only where working on it again can clear it; Discard or a
new message saves it as it is. 'Saved' is said only where the write was confirmed, and a lost acknowledgement is read back. With the
read-back of guided intake (D369): what was left out is shown on its card, and a correction in the advocate's words is read with the
whole matter. Offline, through the served application with scripted models; the words are invented; not browser QA."""
import json
from dataclasses import replace

import pytest

from nm.core_engine import steps, turn
from nm.core_engine.conversation import ConversationRefused, chat_matter_id, shown_of, stored_chat
from nm.shared.model_port import ContextOverflow
from tests.guided import ACTS_FOR
from tests.served_application import OWNER
from tests.test_a_message_while_a_matter_waits import Reader, judged, reading
from tests.test_core_answer_sections import Scripted, scripted_answers, through_turns
from tests.test_core_turn import FileMatterStore, run
from tests.test_core_turn_documents import material

CHAT = stored_chat(OWNER, None, "turn-1")
FIRST = "Asha told me that she delivered the timber on 4 March."
SECOND = "Bela says that no timber ever reached her yard."
CLAIMS = ((FIRST, "Asha", "she delivered the timber on 4 March"), (SECOND, "Bela", "no timber ever reached her yard"))
BRIEF = {"message": f"{ACTS_FOR} {FIRST} {SECOND}", "turn_id": "turn-1", "steps": "interactive"}
SAVED = "Your message and files are saved."


def two_claims(served, faults, change=()):
    """The served model's intake: two claims, the items its review finds at fault, review by review (the last again), and the facts its
    correction gives."""
    first, given = served.model.structured, list(faults)

    def structured(prompt, schema, tier, **kwargs):
        result = first(prompt, schema, tier, **kwargs)
        if prompt.operation == "core_intake_draft" and "remove" in schema["properties"]:
            return replace(result, data={**{name: [] for name in schema["properties"]}, "facts": list(change)})  # D376
        if prompt.operation == "core_intake_draft":
            facts = [{"id": f"F{number}", "speaker": speaker, "reported_by": "", "statement": said, "advocate_words": words,
                      "certainty": "reported"}
                     for number, (words, speaker, said) in enumerate(CLAIMS, 1) if words in prompt.user]
            summary = [{"facts": [fact["id"] for fact in facts], "comparison": ""}] if facts else []
            return replace(result, data={**result.data, "facts": facts, "summary": summary})
        if prompt.operation == "core_intake_review":
            items = given.pop(0) if len(given) > 1 else given[0]
            problems = [{"problem": "The wrong speaker.", "fix": "Name the speaker.", "items": items}] if items else []
            return replace(result, data={"verdict": "revise" if items else "sound", "problems": problems})
        return result
    served.model.structured = structured


def send(served, body=BRIEF):
    return served.client.post("/api/turn", json=body)


def pending(served):
    return served.client.get(f"/api/chats/{CHAT}").json()["pending"]


def record(served):
    return shown_of(served.store.load(chat_matter_id(OWNER, CHAT)))


def withheld(served):
    """A new matter whose whole read-back is at fault, sent: the refusal's detail."""
    scripted_answers(served, Scripted())
    two_claims(served, [["F1", "F2"]])
    reply = send(served)
    assert reply.status_code == 503, reply.text
    return reply.json()["detail"]


def mended(served):
    """The same served model, whose intake now passes its review."""
    two_claims(served, [[]])


# --------------------------------------------------------------- the read-back with a claim left out, through the application ---

def test_one_claim_is_shown_and_saved_and_the_other_is_left_out_with_the_exact_brief_on_reopen(served):
    scripted_answers(served, Scripted())
    two_claims(served, [["F2"]])
    assert send(served).json()["detail"]["code"] == "waiting"
    shown = pending(served)
    assert shown["message"] == BRIEF["message"]
    card = shown["stopped"]["waiting"]
    assert card["after"] == steps.READ
    assert [fact["id"] for fact in card["read_back"]["facts"]] == ["F1"]
    assert card["read_back"]["summary"] == "According to Asha: she delivered the timber on 4 March."
    assert card["read_back"]["withheld"] == [f'A statement, resting on "{SECOND}" (your message).']
    saved = record(served)["steps"]["understood"]["plan"]["proposal"]
    assert [fact["id"] for fact in saved["understanding"]["facts"]] == ["F1"]
    assert [item["id"] for item in saved["withheld"]] == ["F2"]


def test_a_correction_mends_the_claim_named_and_the_other_is_shown_and_saved_as_it_was_reviewed(served):
    scripted_answers(served, Scripted())
    two_claims(served, [["F2"], []], [
        {"id": "F2", "speaker": "Bela", "reported_by": "", "statement": "no timber came", "advocate_words": SECOND, "certainty": "disputed"},
        {"id": "F1", "speaker": "Bela", "reported_by": "", "statement": "Asha never delivered", "advocate_words": FIRST,
         "certainty": "confirmed"}])
    assert send(served).json()["detail"]["code"] == "waiting"
    read = pending(served)["stopped"]["waiting"]["read_back"]
    assert [(fact["fact"], fact["certainty"]) for fact in read["facts"]] == [
        ("According to Asha: she delivered the timber on 4 March.", "reported"), ("According to Bela: no timber came.", "disputed")]
    assert read["summary"] == "According to Asha: she delivered the timber on 4 March. According to Bela: no timber came."
    assert read["withheld"] == []
    saved = record(served)["steps"]["understood"]["plan"]["proposal"]
    assert [fact["speaker"] for fact in saved["understanding"]["facts"]] == ["Asha", "Bela"] and len(saved["review_rounds"]) == 2


def test_a_claim_only_the_second_review_names_is_mended_and_shown_and_saved_with_the_other(served):
    scripted_answers(served, Scripted())
    two_claims(served, [["F1"], ["F2"], []], [
        {"id": "F1", "speaker": "Asha", "reported_by": "", "statement": "she sent it on 4 March", "advocate_words": FIRST, "certainty": "reported"},
        {"id": "F2", "speaker": "Bela", "reported_by": "", "statement": "no timber came", "advocate_words": SECOND, "certainty": "disputed"}])
    assert send(served).json()["detail"]["code"] == "waiting"
    read = pending(served)["stopped"]["waiting"]["read_back"]
    assert [fact["fact"] for fact in read["facts"]] == ["According to Asha: she sent it on 4 March.", "According to Bela: no timber came."]
    assert read["summary"] == "According to Asha: she sent it on 4 March. According to Bela: no timber came."
    assert read["withheld"] == []
    saved = record(served)["steps"]["understood"]["plan"]["proposal"]
    assert [one["verdict"] for one in saved["review_rounds"]] == ["revise", "revise", "sound"] and "withheld" not in saved
    assert pending(served)["stopped"]["waiting"]["read_back"] == read


def test_a_read_back_with_nothing_left_out_says_so_of_nothing(served):
    scripted_answers(served, Scripted())
    two_claims(served, [[]])
    send(served)
    assert pending(served)["stopped"]["waiting"]["read_back"]["withheld"] == []


def test_the_card_is_given_what_no_statement_rests_on_and_the_same_again_on_reopen(served):
    scripted_answers(served, Scripted())
    two_claims(served, [[]])
    left = "Do not write to Bela before the 9th."
    send(served, {**BRIEF, "message": f"{BRIEF['message']} {left}"})
    read = pending(served)["stopped"]["waiting"]["read_back"]
    assert [(part["words"], part["document"], part["page"]) for part in read["unquoted"]] == [(left, "", 0)]
    assert read["withheld"] == []
    assert pending(served)["stopped"]["waiting"]["read_back"] == read


def test_a_part_the_check_still_finds_missing_is_shown_with_its_words_and_costs_nothing_else(served):
    scripted_answers(served, Scripted())
    two_claims(served, [["U1"]])
    left = "Do not write to Bela before the 9th."
    send(served, {**BRIEF, "message": f"{BRIEF['message']} {left}"})
    read = pending(served)["stopped"]["waiting"]["read_back"]
    assert [fact["id"] for fact in read["facts"]] == ["F1", "F2"] and read["unquoted"] == []
    assert read["withheld"] == [
        f'Something in your message or papers that this read-back does not set out: "{left}" (your message).']


def test_the_card_is_given_which_statements_each_view_shows_and_the_same_again_on_reopen(served):
    scripted_answers(served, Scripted())
    two_claims(served, [[]])
    send(served)
    read = pending(served)["stopped"]["waiting"]["read_back"]
    told = {fact["id"]: fact for fact in read["facts"]}
    assert told["F1"]["fact"] == "According to Asha: she delivered the timber on 4 March." and told["F1"]["from"] == "advocate"
    assert read["summary_lines"] == [{"facts": ["F1", "F2"], "comparison": ""}]
    assert read["summary"] == f"{told['F1']['fact']} {told['F2']['fact']}"
    assert [(party["who"], party["facts"], party["role"]) for party in read["parties"]] == [("client", ["F1"], told["F1"]["fact"])]
    assert pending(served)["stopped"]["waiting"]["read_back"] == read


def test_a_read_back_saved_before_is_shown_as_it_was(served):
    """One saved before D372, with no statements named by its views: its own words, as they are."""
    from nm.app.api import _read_back
    scripted_answers(served, Scripted())
    two_claims(served, [[]])
    send(served)
    matter = served.store.load(chat_matter_id(OWNER, CHAT))
    held = record(served)
    read = held["steps"]["understood"]["plan"]["proposal"]["understanding"]
    read.pop("summary_lines")
    read["summary"] = "Asha reports a delivery."
    for party in read["parties"]:
        party.pop("role_facts")
        party["role"] = "seller"
    for fact in read["facts"]:
        for part in ("speaker", "reported_by", "statement", "source"):
            fact.pop(part)
    shown = _read_back(matter, held)
    assert shown["state"] == "ready" and shown["summary"] == "Asha reports a delivery." and "summary_lines" not in shown
    assert [(party["role"], "facts" in party) for party in shown["parties"]] == [("seller", False)]


def test_the_advocate_s_correction_is_read_with_the_whole_matter_and_nothing_stays_left_out(served):
    scripted_answers(served, Scripted())
    two_claims(served, [["F2"]])
    send(served)
    reading(served, Reader(judged(kind="correction", said="Taken as a correction.")))
    two_claims(served, [[]], change=[{"id": "N1", "speaker": "Bela", "reported_by": "", "statement": CLAIMS[1][2],
                                      "advocate_words": SECOND, "certainty": "reported"}])
    reply = served.client.post("/api/turn/message", json={"chat_id": CHAT, "turn_id": "turn-1",
                                                          "message": "It was Bela who said it, in her letter."})
    assert reply.json()["detail"]["code"] == "waiting", reply.text
    card = pending(served)["stopped"]["waiting"]
    assert card["after"] == steps.READ and card["read_back"]["withheld"] == []
    assert len(card["read_back"]["facts"]) == 2


# --------------------------------------------------------------------------------------------- the whole read-back withheld ---

def test_the_exact_brief_stays_with_why_when_the_whole_read_back_is_withheld(served):
    detail = withheld(served)
    assert detail["code"] == "answer_withheld" and detail["kept"] is True and detail["retryable"] is True
    assert detail["chat_id"] == CHAT and SAVED in detail["why"]
    assert record(served)["steps"]["understood"] is None, "nothing of the withheld read-back is kept"
    shown = pending(served)
    assert shown["message"] == BRIEF["message"] and shown["state"] == "stopped"
    stopped = shown["stopped"]
    assert stopped["code"] == "answer_withheld" and stopped["can_continue"] is True and stopped["by_itself"] is False
    assert stopped["needs"].startswith(SAVED)
    listed = served.client.get("/api/work").json()["chats"]
    assert [chat["preview"] for chat in listed] == [BRIEF["message"]]


def test_continue_works_on_the_kept_brief_again(served):
    withheld(served)
    mended(served)
    reply = served.client.post("/api/turn/continue", json={"chat_id": CHAT, "turn_id": "turn-1"})
    assert reply.status_code == 409 and reply.json()["detail"]["code"] == "waiting", reply.text
    card = pending(served)["stopped"]["waiting"]
    assert card["after"] == steps.READ and len(card["read_back"]["facts"]) == 2
    assert pending(served)["message"] == BRIEF["message"]


def test_discard_saves_the_kept_brief_as_it_is(served):
    withheld(served)
    reply = served.client.post("/api/turn/discard", json={"chat_id": CHAT, "turn_id": "turn-1"})
    assert reply.status_code == 200, reply.text
    reopened = served.client.get(f"/api/chats/{CHAT}").json()
    assert "pending" not in reopened
    row, = served.store.load(chat_matter_id(OWNER, CHAT)).brain_chat
    assert row["message"] == BRIEF["message"] and row["activities"] == {"contract": turn.UNANSWERED_CONTRACT}
    assert row["response"]["service_status"].startswith(turn.STOPS["answer_withheld"])


def test_a_new_message_saves_the_kept_brief_first(served):
    withheld(served)
    mended(served)
    send(served, {"message": "Here is the rest.", "turn_id": "turn-2", "chat_id": CHAT, "steps": "interactive"})
    rows = served.store.load(chat_matter_id(OWNER, CHAT)).brain_chat
    assert [row["message"] for row in rows][:1] == [BRIEF["message"]]


# ------------------------------------------------------------------------------------- what is said is only what was confirmed ---

def stop_writes(served, monkeypatch, *, lands):
    """The write that keeps a stop fails: having landed (a lost acknowledgement), or not at all. Returns how often it was tried."""
    commit, tried = served.store.commit, []

    def failing(candidate, **kwargs):
        held = shown_of(candidate) if candidate.id == chat_matter_id(OWNER, CHAT) else None
        if held is None or not held["stopped"] or held["stopped"]["code"] != "answer_withheld":
            return commit(candidate, **kwargs)
        tried.append(1)
        if lands:
            commit(candidate, **kwargs)
        raise OSError("Synthetic storage failure")
    monkeypatch.setattr(served.store, "commit", failing)
    return tried


def test_a_lost_acknowledgement_is_read_back_and_the_brief_is_said_to_be_kept(served, monkeypatch):
    tried = stop_writes(served, monkeypatch, lands=True)
    detail = withheld(served)
    assert tried and detail["kept"] is True and SAVED in detail["why"]
    assert record(served)["stopped"]["code"] == "answer_withheld" and pending(served)["message"] == BRIEF["message"]


def test_a_real_failed_save_is_never_said_to_be_saved_and_the_same_request_then_succeeds(served, monkeypatch):
    with monkeypatch.context() as patch:
        tried = stop_writes(served, patch, lands=False)
        detail = withheld(served)
    assert tried and "kept" not in detail and SAVED not in detail["why"]
    assert detail["committed"] == "unconfirmed", "not known, so never said to be not saved"
    assert record(served)["message"] == BRIEF["message"], "the message saved at Send still stands"
    mended(served)
    again = send(served)
    assert again.status_code == 409 and again.json()["detail"]["code"] == "waiting", again.text
    assert pending(served)["message"] == BRIEF["message"]


def test_a_message_that_could_not_be_saved_at_send_is_said_so_and_sending_it_again_succeeds(served, monkeypatch):
    scripted_answers(served, Scripted())
    two_claims(served, [[]])
    with monkeypatch.context() as patch:
        def refuse(candidate, **kwargs):
            raise OSError("Synthetic storage failure")
        patch.setattr(served.store, "commit", refuse)
        detail = send(served).json()["detail"]
    assert detail["code"] == "message_not_saved" and detail["committed"] == "not_committed" and "kept" not in detail
    again = send(served)
    assert again.json()["detail"]["code"] == "waiting" and pending(served)["message"] == BRIEF["message"]


# ------------------------------------------------------------------- what working on it again cannot clear: no Continue offered ---

def refused_at(served, operation, exc):
    first = served.model.structured

    def structured(prompt, schema, tier, **kwargs):
        if prompt.operation == operation:
            raise exc
        return first(prompt, schema, tier, **kwargs)
    served.model.structured = structured


def test_a_conversation_too_long_to_work_on_keeps_the_brief_and_offers_no_continue(served):
    scripted_answers(served, Scripted())
    refused_at(served, "core_understanding", ContextOverflow("Synthetic overflow"))
    detail = send(served).json()["detail"]
    assert detail["code"] == "context_capacity" and detail["kept"] is True and detail["retryable"] is False
    stopped = pending(served)["stopped"]
    assert stopped["code"] == "context_capacity" and stopped["can_continue"] is False and stopped["needs"].startswith(SAVED)
    assert pending(served)["message"] == BRIEF["message"]
    again = send(served)
    assert again.status_code == 409 and again.json()["detail"]["kept"] is True, "the same request sent again is shown the kept stop"
    assert again.json()["detail"]["chat_id"] == CHAT


def test_an_integrity_refusal_keeps_the_brief_and_nothing_of_the_answer(served):
    scripted_answers(served, Scripted(withhold={"core_response_overview"}))
    detail = send(served, {"message": BRIEF["message"], "turn_id": "turn-1"}).json()["detail"]
    assert detail["code"] == "answer_withheld" and detail["kept"] is True and detail["retryable"] is False
    held = record(served)
    assert held["elements"] == [] and held["steps"]["answered"] is None and held["steps"]["parts"] == {}
    assert held["steps"]["understood"] is None and held["message"] == BRIEF["message"]
    assert pending(served)["stopped"]["code"] == "source_unconfirmed" and pending(served)["stopped"]["can_continue"] is False
    again = served.client.post("/api/turn/continue", json={"chat_id": CHAT, "turn_id": "turn-1"})
    assert again.status_code == 409 and again.json()["detail"]["code"] == "answer_withheld"


def test_a_later_step_withheld_leaves_what_the_earlier_steps_finished_and_the_words_added(served):
    """A matter worked step by step: the research of an earlier go-ahead and what the advocate added stay as they were; nothing of the
    step that was withheld does."""
    from tests.guided import intake
    scripted_answers(served, Scripted())
    mended(served)
    send(served)
    intake(served.client, CHAT)
    body = {"chat_id": CHAT, "turn_id": "turn-1", "choice": "research", "disputes": ["D1"]}
    assert served.client.post("/api/turn/go", json=body).json()["detail"]["code"] == "waiting"
    before = record(served)
    from nm.core_engine.calls import ReleaseWithheld
    refused_at(served, "core_response_writer", ReleaseWithheld("G-CORE: synthetic"))
    reply = served.client.post("/api/turn/go", json={**body, "choice": "write"})
    assert reply.json()["detail"]["code"] == "answer_withheld" and reply.json()["detail"]["kept"] is True
    after = record(served)
    assert after["message"] == BRIEF["message"] and after["steps"]["understood"] == before["steps"]["understood"]
    assert after["steps"]["parts"] == before["steps"]["parts"] and after["steps"]["answered"] is None
    assert after["elements"] == before["elements"]


# --------------------------------------------------------------------------------------------------- the files sent with it ---

def test_the_files_sent_with_a_withheld_message_are_kept_with_it(tmp_path):
    store = FileMatterStore(tmp_path, key="synthetic-turn-fixture")
    documents, model = material(), through_turns(Scripted())
    first = model.structured

    def structured(prompt, schema, tier, **kwargs):
        if prompt.operation == "core_understanding":
            raise ContextOverflow("Synthetic overflow")
        return first(prompt, schema, tier, **kwargs)
    model.structured = structured
    with pytest.raises(ConversationRefused) as refused:
        run(store, model, message="Please look at the memo.", documents=documents)
    assert refused.value.kept
    held = shown_of(store.load(chat_matter_id("owner", stored_chat("owner", None, "t1"))))
    assert json.loads(json.dumps(held["documents"])) == json.loads(json.dumps(list(documents)))
