"""Plan AN.64 (D380; AN.62's step 3) through the HTTP API: a matter has one account. What the advocate verified is what planning rests
on; it changes only by what they send, each change is shown as a change, and nothing that follows is done on a changed part before they
verify it. Offline: the served application with scripted models and invented words - how NM holds an account, not how well a model
reads one; not browser QA."""
import json

import pytest

from nm.core_engine import research, steps
from nm.core_engine.calls import TurnCalls
from nm.core_engine.conversation import save_waiting
from nm.shared.model_port import ProviderUnavailable, SchemaViolation
from tests.accounts import (
    ACTING, ASKED, CHAT, DENIED, DIFFER, KIRAN, LATA, MESSAGE, PAID, SUBJECT, UNSTATED, Matter, account, changes, fact, given, line, party,
    problem, unstated,
)
from tests.read_backs import Intake, page, read_back
from tests.served_application import OWNER

CORRECTED = "It was on 5 May that Kiran paid it, he now says."
KIRAN_NOW = "According to Kiran: he paid the deposit on 5 May."


def on_the_fifth():
    """F1 as the advocate's correction makes it."""
    return changes(facts=[fact("F1", "Kiran", "he paid the deposit on 5 May", CORRECTED)])


def verified(matter):
    return [item["said"] for item in matter.record["verified"]]


def corrected(served, at=steps.OFFER, kind="correction"):
    """A matter whose read-back was verified, then corrected in the advocate's words at the stop named."""
    matter = Matter(served, writes=[account(), on_the_fifth()])
    matter.send()
    matter.to(at)
    matter.before = len(matter.calls)
    reply = matter.say(CORRECTED, kind=kind)
    assert reply.json()["detail"]["code"] == "waiting", reply.text
    return matter


# ------------------------------------------------------------------------------------------- what That is right verifies ---

def test_that_is_right_records_each_item_the_read_back_shows_and_no_view_of_them(served):
    matter = Matter(served)
    matter.send()
    assert "verified" not in matter.record
    before = len(matter.calls)
    matter.press()
    assert verified(matter) == [KIRAN, LATA, "Unit 4B: the flat the deposit was for", "Kiran", "Lata", ASKED, DIFFER]
    assert [item["kind"] for item in matter.record["verified"]] == ["fact", "fact", "subject", "party", "party", "asked", "comparison"]
    assert matter.operations(before) == [], "verifying calls no model"
    assert matter.record["holds"] == {"steers": 0, "added": 0} and steps.valid(matter.held()["go"])


def test_everything_that_is_right_verifies_is_on_the_card_the_advocate_confirms(served):
    """D384, measured by D381: what the advocate told NM not to do was read, reviewed, verified and put on the board, and was not on
    the card they press That is right on."""
    unwanted = "Do not write to Lata."
    matter = Matter(served, message=f"{MESSAGE} {unwanted}", writes=[account(ruled_out=[unwanted])])
    card = matter.send()
    assert card["read_back"]["ruled_out"] == [unwanted]
    matter.press()
    shown = json.dumps(card["read_back"], ensure_ascii=False)
    for item in matter.record["verified"]:
        for said in (item["said"].split(": ", 1) if item["kind"] == "subject" else [item["said"]]):
            assert json.dumps(said, ensure_ascii=False)[1:-1] in shown, item


def test_a_view_that_only_chooses_other_verified_statements_is_no_factual_change():
    proposal, *_ = read_back([account()], [[]], message=MESSAGE)
    understanding = proposal["understanding"]
    marks = [item["mark"] for item in steps.account_items(understanding)]
    chosen = research._shown_once({
        **understanding, "summary_lines": [line("F2"), understanding["summary_lines"][1]],
        "parties": [{**held, "role_facts": ["F2"], "acts_for": ""} for held in understanding["parties"]]})
    assert [item["mark"] for item in steps.account_items(chosen)] == marks, "nor is whom the advocate acts for, which has its own stop"
    other = {"F1": "F4", "F2": "F9"}
    numbered = json.loads(json.dumps(understanding))
    for item in numbered["facts"]:
        item["id"] = other[item["id"]]
    for shown in numbered["summary_lines"]:
        shown["facts"] = [other[name] for name in shown["facts"]]
    assert [item["mark"] for item in steps.account_items(numbered)] == marks, "nor is the number code gave a statement"
    first, second = understanding["facts"]
    moved = {**understanding, "facts": [{**first, "certainty": "uncertain"}, second]}
    differ = [item["kind"] for item in steps.account_items(moved) if item["mark"] not in marks]
    assert differ == ["fact", "comparison"], "a statement's certainty is part of it, and a comparison rests on its statements"
    parted = {**understanding, "parties": [{**held, "parts": [{"proceeding": "Suit 4", "part": held["who"], "words": ACTING}]}
                                           for held in understanding["parties"]]}
    differ = [(item["kind"], item["said"]) for item in steps.account_items(parted) if item["mark"] not in marks]
    assert differ == [("party", "Kiran; Kiran in Suit 4"), ("party", "Lata; Lata in Suit 4")], "their part in a proceeding is"
    assert steps.account_items({"facts": [], "parties": []}) == [], "an understanding that tells no account once has none"


@pytest.mark.parametrize("wrong", [
    {"verified": []}, {"verified": [{"kind": "fact", "said": "x", "mark": "short"}]}, {"verified": [{"kind": "fact", "said": "x"}]},
    {"holds": {"steers": -1, "added": 0}}, {"holds": {"steers": 1}}, {"holds": 2}, {"other": 1}])
def test_a_record_of_what_was_verified_is_read_only_in_its_form(wrong):
    go = steps.guided(steps.first(), factual=True)
    right = {"holds": {"steers": 1, "added": 0}, "verified": [{"kind": "fact", "said": "x", "mark": "a" * 64}]}
    assert steps.valid({**go, "guided": {**go["guided"], **right}})
    assert not steps.valid({**go, "guided": {**go["guided"], **right, **wrong}})


# ------------------------------------------------------------------------------------- planning rests on what was verified ---

def test_the_disputes_are_planned_on_the_account_word_for_word_and_the_plan_keeps_its_mark(served):
    matter = Matter(served)
    matter.send()
    matter.to(steps.OFFER)
    read, before = matter.understood, len(matter.calls)
    matter.press()
    assert matter.stop()["after"] == steps.PROPOSED and matter.record["phase"] == "planned"
    planned = matter.understood
    for part in ("facts", "subjects", "summary", "summary_lines", "asked", "ruled_out"):
        assert planned[part] == read[part], part
    assert [(held["who"], held["client"]) for held in planned["parties"]] == [("Kiran", True), ("Lata", False)]
    assert [dispute["id"] for dispute in planned["disputes"]] == ["D1", "D2"]
    assert matter.proposal["account"] == research.account_mark(read), "bound to the account read back"
    operations = matter.operations(before)
    assert not {"core_intake_draft", "core_intake_review", "core_understanding"} & set(operations)
    assert operations.count("core_research_understand") == operations.count("core_research_check") == 1
    form, = matter.forms("core_research_understand")
    assert set(form["properties"]) == {"needs_research", "no_research_reason", "disputes", "related_points", "client_side",
                                       "account_points"}, "the planner writes none of the account"
    assert [(item["id"], item["shown"]) for item in matter.planned_on()["facts"]] == [("F1", KIRAN), ("F2", LATA)]
    assert matter.prompts["core_research_understand"] == research.PLAN, "asked for the plan of it alone"
    assert research.PLAN.endswith(research.UNDERSTAND[research.UNDERSTAND.index("- The separate disputes."):]), "in the same words"
    assert "is fixed here" in matter.asked("core_research_check")[0], "and its check is told the account is not for it to word"


def test_a_plan_whose_account_is_not_the_one_it_was_made_on_is_refused(served):
    matter = Matter(served)
    matter.send()
    matter.to(steps.PROPOSED)
    proposal, context = matter.proposal, json.loads(matter.asked("core_intake_draft")[0])
    assert research.accept(proposal, context)["proposal"] == proposal
    altered = json.loads(json.dumps(proposal))
    altered["understanding"]["subjects"][0]["what"] = "the house the deposit was for"
    with pytest.raises(SchemaViolation, match="not the one it was made on"):
        research.accept(altered, context)
    plain = {name: value for name, value in proposal.items() if name != "account"}
    assert research.accept(plain, context)["proposal"] == plain, "a plan saved without the mark reads as before"


def test_what_the_plan_says_is_checked_and_the_account_is_not_checked_again(served):
    matter = Matter(served)
    matter.subject["disputes"][0]["fact_ids"] = ["F9"]
    matter.subject["disputes"][1]["why_it_matters"] = "About Rs. 900000 is at stake."
    matter.send()
    matter.to(steps.PROPOSED)
    found = [item["problem"] for item in matter.proposal["review_rounds"][0]["code_problems"]]
    assert len(found) == 2 and "facts that do not exist: ['F9']" in found[0] and "900000" in found[1]
    form, = matter.forms("core_research_revise")
    assert "client_side" in form["properties"]["understanding"]["properties"], "revised once, in the form that holds no account"


def test_whose_side_the_people_are_on_is_the_planners_and_whom_the_advocate_acts_for_is_the_advocates(served):
    matter = Matter(served)
    matter.client_side = ("P2",)
    matter.send()
    matter.to(steps.PROPOSED)
    assert [held["client"] for held in matter.understood["parties"]] == [True, True]
    assert [held["acts_for"] for held in matter.understood["parties"]] == [ACTING, ""]


def test_a_plan_that_names_people_the_account_does_not_hold_is_found_by_code(served):
    matter = Matter(served)
    matter.client_side = ("P9",)
    matter.send()
    matter.to(steps.PROPOSED)
    found, = matter.proposal["review_rounds"][0]["code_problems"]
    assert "people the account does not hold: ['P9']" in found["problem"]


def test_what_was_left_out_and_what_is_not_quoted_go_with_the_account_into_its_plan(served):
    third = "Their agent says that he kept the receipt."
    whole = account(facts=[*account()["facts"], fact("F3", "the owner", "he kept the receipt", third)])
    matter = Matter(served, message=f"{MESSAGE} {third}", writes=[whole], reviews=[[problem("F3")], [problem("F3")]])
    matter.send()
    matter.to(steps.OFFER)
    read = matter.proposal
    assert read["withheld"] and read["unquoted"]
    matter.to(steps.PROPOSED)
    assert (matter.proposal["withheld"], matter.proposal["unquoted"]) == (read["withheld"], read["unquoted"])


def test_planning_without_an_account_is_asked_for_exactly_as_before(served):
    matter = Matter(served)
    served.model.way, served.model.way_reading = "end_to_end", "Work the whole matter through."
    reply = served.client.post("/api/turn", json={"message": MESSAGE, "turn_id": "turn-1", "steps": "interactive"})
    assert reply.status_code == 200, reply.text
    assert matter.forms("core_research_understand") == [research.UNDERSTANDING_V13]
    assert matter.prompts["core_research_understand"] == research.UNDERSTAND
    assert "The account of the matter" not in matter.asked("core_research_understand")[0]


def test_end_to_end_at_the_read_back_plans_on_it_as_it_stands(served):
    matter = Matter(served)
    matter.send()
    before = len(matter.calls)
    reply = matter.go("end_to_end")
    assert reply.status_code == 200, reply.text
    assert "core_intake_draft" not in matter.operations(before)
    assert [item["shown"] for item in matter.planned_on()["facts"]] == [KIRAN, LATA]
    saved, = served.store.list_for(OWNER).matters
    assert saved.brain_chat, "the answer is saved, its plan and its account checked again as it is"


# ------------------------------------------------------------------------------------------------- whom the advocate acts for ---

def test_a_message_that_only_says_whom_they_act_for_adds_those_words_and_asks_nothing_to_be_verified_again(served):
    matter = Matter(served, message=UNSTATED, writes=[unstated(), changes(parties=[{"id": "P1", **party("Kiran", acts_for=ACTING)}])])
    matter.send()
    matter.press()
    assert matter.stop()["after"] == steps.CLIENT
    read, shown, before = matter.understood, verified(matter), len(matter.calls)
    assert matter.say(f"{ACTING}.", kind="information").json()["detail"]["code"] == "waiting"
    card = matter.stop()
    assert card["after"] == steps.OFFER, "straight to the offer: nothing that was verified changed"
    assert card["client"] == [{"who": "Kiran", "words": ACTING}]
    assert matter.understood["facts"] == read["facts"] and verified(matter) == shown
    assert matter.understood["parties"][0]["role_facts"] == ["F1"], "what came back empty for the party is as it was"
    assert [name for name in matter.operations(before) if name.startswith("core_intake")] == ["core_intake_draft", "core_intake_review"]
    form, = matter.forms("core_intake_draft", before)
    assert "remove" in form["properties"], "the writer is asked for what changes, never for the whole again"
    assert matter.reviewed()[-1]["items_to_check"] == ["P1.acts_for"]
    assert matter.reviewed()[-1]["sent_since"] == {"messages": [{"source_id": "turn-1:advocate", "words": f"{ACTING}."}], "papers": []}


def test_a_correction_of_what_was_missed_leaves_the_rest_of_the_party_as_it_was(served):
    matter = Matter(served, message=UNSTATED, writes=[unstated(), changes(), changes(parties=[{"id": "P1", **party("Kiran", acts_for=ACTING)}])])
    matter.send()
    matter.reviews = [[problem("U2")]]
    matter.say(f"{ACTING}.", kind="information")
    kiran = matter.understood["parties"][0]
    assert (kiran["role_facts"], kiran["acts_for"]) == (["F1"], ACTING)
    assert matter.stop()["read_back"]["withheld"] == []


def test_a_change_of_what_the_matter_concerns_puts_its_comparisons_to_the_review(served):
    said = "Unit 4B is the shop, not the flat."
    matter = Matter(served, writes=[account(), changes(subjects=[{"id": "S1", **SUBJECT, "what": "the shop", "words": said}])])
    matter.send()
    matter.say(said)
    assert set(matter.reviewed()[-1]["items_to_check"]) == {"S1", "summary.2"}, "a comparison may name what the matter concerns"


def test_what_comes_back_empty_for_a_party_is_as_it_was_unless_it_is_removed():
    suit, appeal = {"proceeding": "Suit 4", "part": "plaintiff", "words": "w1"}, {"proceeding": "Appeal 2", "part": "appellant", "words": "w2"}
    stands = {"parties": [party("Lata", "F2"), {**party("Kiran", "F1", acts_for=ACTING), "parts": [suit, appeal]}]}

    def filled(given, remove=()):
        back, = research._filled(stands, {"parties": [given], "remove": list(remove)})["parties"]
        return back["role_facts"], back["acts_for"], back["parts"]
    alone = {"id": "P2", **party("Kiran")}
    assert filled(alone) == (["F1"], ACTING, [suit, appeal])
    assert filled({"id": "N1", **party("kiran")}) == (["F1"], ACTING, [suit, appeal]), "named without its id"
    assert filled(alone, ["P2.role", "P2.acts_for", "P2.part1"]) == ([], "", [appeal])
    other = {**suit, "part": "defendant"}
    assert filled({**alone, "parts": [other]}) == (["F1"], ACTING, [appeal, other]), "a part given again takes its place"
    assert filled({"id": "N1", **party("Omar")}) == ([], "", []), "and someone new is as given"


def test_a_new_client_reopens_the_confirmations_made_for_another():
    go = steps.guided(steps.first(), factual=True)
    go["guided"].update(client=[{"who": "Kiran", "words": ACTING}], confirmed={"D1": "a" * 64}, phase="planned")
    again = steps.representing(go, [{"who": "Lata", "words": "I act for Lata"}])["guided"]
    assert again["client"][0]["who"] == "Lata" and again["confirmed"] == {}
    assert steps.representing(go, [{"who": "Kiran", "words": ACTING}])["guided"]["confirmed"] == {"D1": "a" * 64}


# ------------------------------------------------------------------------------------------------------ a change of the account ---

def test_a_correction_changes_what_it_names_is_shown_as_a_change_and_is_verified_before_planning(served):
    matter = corrected(served)
    card = matter.stop()
    assert card["after"] == steps.READ and (card["done_said"], card["next_said"]) == steps.REREAD_SAID
    assert card["changes"] == {"new": [KIRAN_NOW, DIFFER], "gone": [KIRAN]}, "with the comparison that rests on what changed"
    assert [item["fact"] for item in card["read_back"]["facts"]] == [KIRAN_NOW, LATA], "the rest stands word for word"
    assert "core_research_understand" not in matter.operations(matter.before)
    shown = matter.reviewed()[-1]
    assert set(shown["items_to_check"]) == {"F1", "P1.role", "summary.1", "summary.2"}, "what changed, and the views that show it"
    was = [item["shown"] for item in shown["changed_from"] if item["kind"] == "fact"]
    assert was == [KIRAN], "the review is told what each said before"
    refused = matter.press(card, choice="identify")
    assert refused.json()["detail"]["code"] == "not_offered", "no planning on an account that was not verified"
    matter.press()
    assert matter.stop()["after"] == steps.OFFER and KIRAN_NOW in verified(matter) and KIRAN not in verified(matter)
    matter.press()
    assert matter.stop()["after"] == steps.PROPOSED
    assert [item["shown"] for item in matter.planned_on()["facts"]] == [KIRAN_NOW, LATA]


def test_a_statement_resting_on_a_later_message_or_paper_is_shown_with_its_place(served):
    words = "The receipt is dated 5 May."
    matter = Matter(served, writes=[account(), changes(facts=[
        fact("F1", "Kiran", "he paid the deposit on 5 May", CORRECTED), fact("N1", "", "it is dated 5 May", words)])])
    matter.send()
    reply = matter.say(CORRECTED, papers=[matter.paper(words)])
    assert reply.json()["detail"]["code"] == "waiting", reply.text
    read = matter.stop()["read_back"]
    assert [item["from"] for item in read["facts"]] == ["advocate", "advocate", "document"], "each where its words stand"
    assert [(place["document"], place["page"]) for place in read["facts"][2]["places"]] == [("Receipt.txt", 1)]
    assert read["withheld"] == [] and given(matter.asked("core_intake_draft")[-1])["sent_since"]["papers"] == ["Receipt.txt"]


def test_a_verification_of_the_read_back_as_it_was_is_refused_once_it_changed(served):
    matter = Matter(served, writes=[account(), on_the_fifth()])
    first = matter.send()
    matter.say(CORRECTED)
    assert matter.press(first).json()["detail"]["code"] == "not_offered", "bound to the read-back shown"
    card = matter.stop()
    assert card["after"] == steps.READ and "changes" not in card, "nothing was verified yet, so nothing changed since"
    matter.press()
    assert matter.stop()["after"] == steps.OFFER and KIRAN_NOW in verified(matter)


def test_the_changed_read_back_and_what_changed_are_the_same_when_the_matter_is_opened_again(served):
    matter = corrected(served)
    shown = matter.stop()
    assert served.login().get(f"/api/chats/{CHAT}").json()["pending"]["stopped"]["waiting"] == shown
    assert matter.record["holds"] == {"steers": 1, "added": 0}


def test_a_correction_at_the_proposal_plans_again_on_the_changed_account_after_it_is_verified(served):
    matter = corrected(served, at=steps.PROPOSED)
    assert matter.stop()["after"] == steps.READ and matter.record["phase"] == "facts"
    assert not [name for name in matter.operations(matter.before) if name.startswith("core_research")]
    matter.to(steps.PROPOSED)
    assert matter.understood["facts"][0]["fact"] == KIRAN_NOW
    assert matter.operations().count("core_research_understand") == 2


def test_a_rethink_after_the_disputes_are_confirmed_stops_at_the_changed_read_back_before_any_research(served):
    matter = Matter(served, writes=[account(), on_the_fifth()])
    matter.send()
    matter.to("understood")
    before = len(matter.calls)
    matter.go("research", ["D1"])
    assert set(matter.held()["steps"]["parts"]) == {"D1"}
    researching = set(matter.operations(before))
    assert researching
    before = len(matter.calls)
    matter.say(CORRECTED, kind="rethink")
    card = matter.stop()
    assert card["after"] == steps.READ and card["next_said"] == steps.REREAD_PLANNED_SAID
    assert card["changes"]["gone"] == [KIRAN] and matter.record["phase"] == "planned"
    assert matter.record["holds"] == {"steers": 1, "added": 0}
    operations = matter.operations(before)
    assert operations.count("core_intake_draft") == operations.count("core_research_understand") == 1
    assert not researching & set(operations), "nothing is researched on what they have not verified"
    assert matter.held()["steps"]["parts"] == {}, "research made on the account as it was is not kept as if it were on this one (D79)"
    matter.press()
    assert matter.stop()["after"] != steps.READ and KIRAN_NOW in verified(matter)


def test_a_rethink_takes_up_what_was_added_before_it_as_well(served):
    kept = "Their agent kept the receipt, Kiran now tells me."
    matter = Matter(served, writes=[account(), changes(facts=[fact("N1", "Kiran", "their agent kept the receipt", kept)]), changes()])
    matter.send()
    matter.to("understood")
    matter.say(kept, kind="information")
    assert len(matter.asked("core_intake_draft")) == 1 and matter.record["holds"] == {"steers": 0, "added": 0}, "as 48h has it"
    matter.say("Think again about it all, please.", kind="rethink")
    assert matter.stop()["changes"]["new"] == ["According to Kiran: their agent kept the receipt."]
    sent = given(matter.asked("core_intake_draft")[-1])["sent_since"]["messages"]
    assert sorted(item["words"] for item in sent) == [kept, "Think again about it all, please."]
    assert matter.record["holds"] == {"steers": 1, "added": 1}
    matter.say("And once more.", kind="rethink")
    assert "remove" in matter.forms("core_intake_draft")[-1]["properties"], "the account it holds stands, and is not read whole again"
    assert [item["words"] for item in given(matter.asked("core_intake_draft")[-1])["sent_since"]["messages"]] == ["And once more."]


def test_a_rethink_that_changes_no_fact_asks_nothing_to_be_verified_again(served):
    matter = Matter(served, writes=[account(), changes()])
    matter.send()
    matter.to("understood")
    matter.say("Think again about how the two disputes are divided, please.", kind="rethink")
    assert matter.stop()["after"] in (steps.PROPOSED, "understood") and KIRAN in verified(matter)


def test_where_nothing_changed_and_nothing_new_is_unquoted_no_review_is_made(served):
    matter = Matter(served, message=UNSTATED, writes=[unstated()])
    matter.send()
    before = len(matter.calls)
    matter.say(ASKED, kind="information")  # it is quoted already
    assert "core_intake_draft" in matter.operations(before) and "core_intake_review" not in matter.operations(before)
    matter.say("Their caretaker saw the envelope change hands.", kind="information")
    shown = matter.reviewed()[-1]
    assert shown["items_to_check"] == [], "every item stands as it was reviewed"
    assert [item["words"] for item in shown["passages_not_quoted"]] == ["Their caretaker saw the envelope change hands."]
    assert [item["words"] for item in shown["sent_since"]["messages"]] == ["Their caretaker saw the envelope change hands."]


def test_what_stood_unquoted_before_is_not_put_to_the_review_again(served):
    rooms, cousin, keys = "The flat has two rooms and the keys are with their agent.", "Their cousin kept one.", "the keys are with their agent"
    matter = Matter(served, message=f"{MESSAGE} {rooms}", writes=[account(), changes(), changes(facts=[fact("N1", "the advocate", keys, keys)])])
    matter.send()

    def unquoted():
        return [item["words"] for item in matter.reviewed()[-1].get("passages_not_quoted", ())]
    assert rooms in unquoted()
    matter.say(cousin, kind="information")
    assert unquoted() == [cousin], "it joins the message before as one text, whose end stood unquoted already"
    matter.say(ASKED, kind="information")
    assert unquoted() == [] and matter.reviewed()[-1]["items_to_check"] == ["F3"], "nor is what is left of a stretch now quoted in part"


def test_what_the_review_finds_missing_of_what_was_sent_may_be_put_right_in_any_item(served):
    said = "He now says it was on 5 May that he paid it."
    matter = Matter(served, writes=[account(), changes(),
                                    changes(facts=[fact("F1", "Kiran", "he paid the deposit on 5 May", said)])])
    matter.send()
    matter.reviews = [[problem("U2", said="The payment's date is corrected here.")]]
    matter.say(said)
    read = matter.stop()["read_back"]
    assert [item["fact"] for item in read["facts"]] == [KIRAN_NOW, LATA] and read["withheld"] == []


def test_a_correction_after_a_later_message_is_given_one_numbering_and_no_statement_goes_for_another(served):
    """D393: the read-back that stands and the one reviewed number their statements differently wherever something was left out, taken
    out or merged between them - and a correction by the numbers of the first wrote over a statement nobody had spoken of."""
    owner, rooms, cousin = "The owner kept a receipt.", "The flat has two rooms.", "Lata's cousin saw him pay."
    whole = account(facts=[fact("F1", "the owner", "he kept a receipt", owner), fact("F2", "Kiran", "he paid the deposit on 3 May", PAID),
                           fact("F3", "Lata", "no deposit reached her", DENIED), fact("F4", "the advocate", "the flat has two rooms", rooms)],
                    parties=[party("Kiran", "F2", acts_for=ACTING), party("Lata", "F3")],
                    summary=[line("F2"), line("F2", "F3", comparison=DIFFER)])
    matter = Matter(served, message=f"{owner} {rooms} {MESSAGE}", writes=[whole], reviews=[[problem("F1")], [problem("F1")]])
    matter.send()
    said = "He now says it was on 5 May that he paid it."
    stood = {item["id"]: item["statement"] for item in matter.understood["facts"]}
    assert stood == {"F2": "he paid the deposit on 3 May", "F3": "no deposit reached her", "F4": "the flat has two rooms"}

    def corrected():
        """The writer gives what it corrects by the id it is shown for that statement."""
        shown = json.loads(matter.asked("core_intake_draft")[-1].split("issues found:\n", 1)[1])["draft"]["facts"]
        paid, = [item["id"] for item in shown if "paid the deposit" in item["statement"]]
        matter.writes = [changes(facts=[fact(paid, "Kiran", "he paid the deposit on 5 May", said)])]

    def finds():
        missing, = [item["id"] for item in matter.reviewed()[-1]["passages_not_quoted"] if said in item["words"]]
        matter.reviews = [[problem(missing, said="The day he paid is corrected here.")]]
        matter.while_running["core_intake_draft"] = corrected
    matter.writes, matter.while_running["core_intake_review"] = [changes(facts=[fact("N1", "their cousin", "Kiran paid", cousin)])], finds
    matter.say(f"{cousin} {said}")
    again = matter.asked("core_intake_draft")[-1]
    standing, reviewed = given(again), json.loads(again.split("issues found:\n", 1)[1])["draft"]
    assert "read_back" not in standing and standing["sent_since"]["messages"] and "The read-back that stands" not in again
    assert not any("id" in item for item in standing["changed_from"]), "what stood is told without the numbers it had"
    assert {item["statement"] for item in reviewed["facts"]} > {"no deposit reached her", "the flat has two rooms"}
    assert [item["statement"] for item in matter.understood["facts"]] == [
        "he paid the deposit on 5 May", "no deposit reached her", "the flat has two rooms", "Kiran paid"]


def test_the_first_writing_after_a_later_message_has_the_read_back_that_stands_by_its_ids(served):
    matter = Matter(served)
    matter.send()
    matter.say("Nothing to add.", kind="information")
    standing = given(matter.asked("core_intake_draft")[-1])
    assert [item["id"] for item in standing["read_back"]["facts"]] == ["F1", "F2"] and "changed_from" not in standing


def test_a_correction_is_told_what_the_read_back_that_stood_said_that_is_not_set_out_now(served):
    said = "He now says it was on 5 May that he paid it."
    matter = Matter(served, writes=[account(), changes(facts=[fact("F1", "Kiran", "he paid the deposit on 5 May", said)]), changes()])
    matter.send()
    matter.reviews = [[problem("F1", said="The day is not clear.")]]
    matter.say(said)
    standing = given(matter.asked("core_intake_draft")[-1])
    assert KIRAN in [item.get("shown") for item in standing["changed_from"]]
    assert "takes its place, beside what it said that is not set out so now" in " ".join(matter.prompts["core_intake_draft"].split())


def test_a_change_still_at_fault_is_left_out_alone_and_every_verified_item_stands(served):
    added = "Lata's brother paid her back on 9 May."
    matter = Matter(served, writes=[account(), changes(facts=[fact("N1", "Lata", "her brother repaid her", added)])])
    matter.send()
    matter.to(steps.OFFER)
    matter.reviews = [[problem("F3")], [problem("F3")]]
    matter.say(added)
    card = matter.stop()
    assert card["after"] == steps.OFFER, "what was verified is what is held"
    assert [item["fact"] for item in card["read_back"]["facts"]] == [KIRAN, LATA]
    assert len(card["read_back"]["withheld"]) == 1 and added in card["read_back"]["withheld"][0]


def test_a_change_resting_on_words_nobody_sent_is_found_by_code_and_left_out(served):
    matter = Matter(served, writes=[account(), changes(facts=[fact("N1", "Lata", "she was repaid", "These words were never sent.")])])
    matter.send()
    matter.say("There is nothing to change.", kind="information")
    read = matter.stop()["read_back"]
    assert [item["fact"] for item in read["facts"]] == [KIRAN, LATA]
    assert len(read["withheld"]) == 1 and "could not place" in read["withheld"][0]


def test_something_taken_out_is_put_to_the_review_though_nothing_else_changed(served):
    matter = Matter(served, writes=[account(), changes(remove=["S1"])])
    matter.send()
    matter.say(ASKED, kind="information")
    shown = matter.reviewed()[-1]
    assert shown["items_to_check"] == [] and "passages_not_quoted" not in shown
    assert [item["kind"] for item in shown["changed_from"]] == ["subject"] and matter.understood["subjects"] == []


def test_what_was_left_out_before_stays_said_until_it_is_set_out(served):
    third = "Their agent says that he kept the receipt."
    whole = account(facts=[*account()["facts"], fact("F3", "the owner", "he kept the receipt", third)])
    matter = Matter(served, message=f"{MESSAGE} {third}", writes=[whole], reviews=[[problem("F3")], [problem("F3")]])
    matter.send()
    assert len(matter.stop()["read_back"]["withheld"]) == 1
    matter.say("Please go on.", kind="information")
    assert third in matter.stop()["read_back"]["withheld"][0], "a message that does not touch it leaves it said"
    told, = given(matter.asked("core_intake_draft")[-1])["left_out"]
    assert told["words"] == third and told["why"], "and the writer is told of it"
    matter.writes = [changes(facts=[fact("N1", "their agent", "he kept the receipt", third)])]
    matter.say("It was their agent who said that of the receipt.")
    read = matter.stop()["read_back"]
    assert read["withheld"] == [] and read["facts"][-1]["fact"] == "According to their agent: he kept the receipt."


# -------------------------------------------------------------------------------- what was sent repeats what is quoted already ---

@pytest.mark.parametrize("repeats", [
    "About Unit 4B: there is nothing more to add for now.", f"{ACTING}, as I said. There is nothing more to add.",
    f'You quote "{PAID}" and that is as I have it.', MESSAGE])
def test_words_sent_again_cost_no_verified_item_and_ask_nothing_again(served, repeats):
    matter = Matter(served)
    matter.send()
    matter.to(steps.OFFER)
    read = matter.understood
    matter.say(repeats, kind="information")
    card = matter.stop()
    assert card["after"] == steps.OFFER and matter.understood["facts"] == read["facts"]
    assert card["client"] == [{"who": "Kiran", "words": ACTING}] and card["read_back"]["withheld"] == []
    assert matter.operations().count("core_intake_draft") == 2, "no correction is asked for what stood"
    matter.press()
    assert matter.stop()["after"] == steps.PROPOSED, "and the account is planned on, as it was"


def test_a_paper_sent_again_costs_no_statement_its_place():
    words = "The van left at six."
    sent = [page(1, f"{words} The driver signed for it.", name="Log")]
    whole = account(facts=[fact("F1", "", "the van left at six", words)], parties=[], subjects=[], asked=[], summary=[line("F1")])
    proposal, _, before, _ = read_back([whole], [[]], message="See the log.", documents=sent)
    after = {**before, "documents": [*sent, page(1, f"{words} The driver signed for it.", name="Log copy", document=2)]}
    model = Intake([changes()], [[]])
    held = research.intake(TurnCalls(model), after, standing=proposal, before=before)["proposal"]
    assert held["understanding"]["facts"] == proposal["understanding"]["facts"], "it stands where it was found"
    assert "withheld" not in held and research.accept(held, after)["proposal"] == held
    assert given(model.calls[0].user)["sent_since"] == {"messages": [], "papers": ["Log copy"]}


# --------------------------------------------------------------------------------------- what planning finds beside the account ---

def test_what_planning_finds_beside_the_account_is_said_with_its_place_and_nothing_rests_on_it(served):
    words, why = "The flat is Unit 4B.", "It may be let, not sold."
    matter = Matter(served, points=[{"words": words, "why": why}])
    matter.send()
    card = matter.to(steps.PROPOSED)
    assert card["left_open"]["beside"] == [{"words": words, "why": why, "document": "", "page": 0}]
    assert card["left_open"]["beside_said"] == steps.POINTS_SAID and card["left_open"]["points"] == []
    assert len(matter.understood["facts"]) == 2, "nothing is added to the account by it"
    move, = [go for go in card["gos"] if go["choice"] == "confirm"]
    assert move["said"] == "Confirm the disputes"
    altered = json.loads(json.dumps(matter.proposal))
    altered["account_points"][0]["page"] = 3
    with pytest.raises(SchemaViolation, match="not where it says"):
        research.accept(altered, json.loads(matter.asked("core_intake_draft")[0]))
    matter.writes = [changes(facts=[fact("N1", "the advocate", "the flat is Unit 4B", words)])]
    matter.say("Yes, put the flat in the read-back.")
    assert given(matter.asked("core_intake_draft")[-1])["found_beside"] == [
        {"words": words, "source_id": "turn-1:advocate", "why": why}]
    assert "According to the advocate: the flat is Unit 4B." in matter.stop()["changes"]["new"]


def test_words_that_stand_in_two_originals_are_placed_in_neither():
    context = {"latest": {}, "documents": [page(1, "The van left."), page(1, "The van left.", name="Copy", document=2)]}
    placed, found = research._account_points([{"words": "The van left.", "why": "It bears on delivery."}], context)
    assert placed == [] and "stands in 2 places" in found[0]["problem"]


def test_words_planning_cannot_place_are_never_shown_as_the_advocates(served):
    matter = Matter(served, points=[{"words": "The flat was let to Lata.", "why": "It bears on possession."}])
    matter.send()
    card = matter.to(steps.PROPOSED)
    assert "stands in 0 places" in matter.proposal["review_rounds"][0]["code_problems"][0]["problem"], "its writer was asked once"
    assert "account_points" not in matter.proposal and "left_open" not in card, "and what is not found is no fault of the plan kept"


# --------------------------------------------------------------------------------------- a planning check that is not satisfied ---

def test_what_the_planning_check_still_finds_is_said_before_the_disputes_are_confirmed(served):
    fault = {"problem": "Dispute 2 assumes a tenancy the account does not state.", "fix": "Leave it open."}
    matter = Matter(served, checks=[fault])
    matter.send()
    card = matter.to(steps.PROPOSED)
    assert card["left_open"]["said"] == steps.OPEN_SAID and card["left_open"]["points"] == [fault["problem"]]
    move, = [go for go in card["gos"] if go["choice"] == "confirm"]
    assert move["said"] == steps.CONFIRM_OPEN_SAID
    assert matter.stop()["left_open"] == card["left_open"], "the same when it is opened again"
    matter.press()
    assert matter.stop()["after"] == "understood", "the decision stays the advocate's"


def test_a_planning_check_that_could_not_be_made_is_said(served):
    matter = Matter(served)
    matter.send()
    matter.to(steps.OFFER)

    def unreachable():
        raise ProviderUnavailable("Synthetic provider outage")
    matter.while_running["core_research_check"] = unreachable
    matter.press()
    card = matter.stop()
    assert card["after"] == steps.PROPOSED and card["left_open"]["said"] == steps.UNCHECKED_SAID


def test_a_sound_plan_says_nothing_is_open(served):
    matter = Matter(served)
    matter.send()
    assert "left_open" not in matter.to(steps.PROPOSED)
    noted = [{"code_problems": [], "verdict": "sound", "problems": [{"problem": "A remark.", "fix": ""}]}]
    assert steps._left_open({"understood": {"plan": {"proposal": {"review_rounds": noted}}}}) is None, "nor does a check that found it sound"


# ----------------------------------------------------------------------------------- words sent while the disputes are planned ---

def test_a_change_sent_while_the_disputes_are_planned_is_read_back_before_they_are(served):
    matter = Matter(served, writes=[account(), on_the_fifth()])
    matter.send()
    matter.to(steps.OFFER)
    matter.steers_at("core_research_understand", CORRECTED)
    matter.press()
    card = matter.stop()
    assert card["after"] == steps.READ and card["changes"]["gone"] == [KIRAN] and matter.record["phase"] == "facts"
    assert "core_research_check" not in matter.operations(), "the plan begun on it as it was is not finished"
    matter.press()
    assert matter.stop()["after"] == steps.OFFER, "and the disputes are offered again"
    matter.press()
    assert matter.stop()["after"] == steps.PROPOSED and matter.planned_on()["facts"][0]["shown"] == KIRAN_NOW


def test_a_change_sent_while_a_matter_is_worked_to_its_end_is_planned_on_without_a_stop(served):
    matter = Matter(served, writes=[account(), on_the_fifth()])
    matter.send()
    matter.to(steps.OFFER)
    matter.steers_at("core_research_understand", CORRECTED)
    reply = matter.go("end_to_end")
    assert reply.status_code == 200, reply.text
    assert matter.planned_on()["facts"][0]["shown"] == KIRAN_NOW


# ------------------------------------------------------------------------------------------------------- an interrupted run ---

def test_an_interrupted_read_back_of_a_correction_takes_the_correction_up_on_continue(served):
    matter = Matter(served, writes=[account(), on_the_fifth()])
    matter.send()
    matter.to(steps.OFFER)
    matter.stops_at("core_intake_draft")
    with pytest.raises(RuntimeError):
        matter.say(CORRECTED)
    assert [item["fact"] for item in matter.understood["facts"]] == [KIRAN, LATA] and matter.record["holds"]["steers"] == 0
    assert matter.go_on().json()["detail"]["code"] == "waiting"
    assert matter.stop()["after"] == steps.READ and matter.stop()["changes"]["gone"] == [KIRAN]
    assert matter.record["holds"] == {"steers": 1, "added": 0}


def test_an_interrupted_rethink_of_a_confirmed_matter_is_taken_up_whole_on_continue(served):
    matter = Matter(served, writes=[account(), on_the_fifth(), on_the_fifth()])
    matter.send()
    matter.to("understood")
    matter.stops_at("core_research_understand")
    with pytest.raises(RuntimeError):
        matter.say(CORRECTED, kind="rethink")
    assert [dispute["id"] for dispute in matter.understood["disputes"]] == ["D1", "D2"], "the plan made before stands meanwhile"
    assert matter.go_on().json()["detail"]["code"] == "waiting"
    assert matter.stop()["after"] == steps.READ and matter.understood["facts"][0]["fact"] == KIRAN_NOW


def test_a_run_interrupted_once_the_read_back_was_saved_is_continued_from_it(served, monkeypatch):
    matter = Matter(served)
    with monkeypatch.context() as patched:
        def stopped(self, step, held=None):
            raise RuntimeError("the server stopped here")
        patched.setattr(steps.Gate, "after", stopped)
        with pytest.raises(RuntimeError):
            matter.send()
    before = len(matter.calls)
    assert matter.go_on().json()["detail"]["code"] == "waiting"
    assert matter.stop()["after"] == steps.READ and [item["fact"] for item in matter.stop()["read_back"]["facts"]] == [KIRAN, LATA]
    assert matter.operations(before) == [], "nothing was sent since: it stands, and no model is asked"


def test_planning_continued_with_nothing_new_makes_no_read_back_again(served):
    matter = Matter(served)
    matter.send()
    matter.to(steps.OFFER)
    matter.stops_at("core_research_understand")
    with pytest.raises(RuntimeError):
        matter.press()
    before = len(matter.calls)
    assert matter.go_on().json()["detail"]["code"] == "waiting"
    assert matter.stop()["after"] == steps.PROPOSED
    assert not {"core_intake_draft", "core_intake_review"} & set(matter.operations(before))


def test_a_withheld_amendment_leaves_the_verified_account_as_it_was(served):
    matter = Matter(served, writes=[account(), changes(remove=["F1", "F2", "S1"])])
    matter.send()
    matter.to(steps.OFFER)
    matter.reviews = [[problem("omitted")], [problem("omitted")]]
    reply = matter.say(CORRECTED)
    assert reply.json()["detail"]["code"] == "answer_withheld", reply.text
    assert [item["fact"] for item in matter.understood["facts"]] == [KIRAN, LATA], "what was verified is not lost"
    matter.writes, matter.reviews = [on_the_fifth()], []
    assert matter.go_on().json()["detail"]["code"] == "waiting"
    assert matter.stop()["changes"]["gone"] == [KIRAN]


# ---------------------------------------------------------------------------------------------------- records saved before this ---

def test_a_record_that_says_neither_what_was_verified_nor_which_messages_it_holds_is_read_whole_and_verified_again(served):
    matter = Matter(served, writes=[account(), account()])
    matter.send()
    matter.to(steps.OFFER)
    saved = matter.held()
    for name in ("verified", "holds"):
        saved["go"]["guided"].pop(name)
    assert steps.valid(saved["go"]) and steps.guided_stop(saved["go"], saved["steps"]) == steps.OFFER, "read as before"
    stored, = served.store.list_for(OWNER).matters
    save_waiting(served.store, stored, saved)
    before = len(matter.calls)
    matter.say("Please go on.", kind="information")
    form, = matter.forms("core_intake_draft", before)
    assert "remove" not in form["properties"], "nothing says which messages it holds"
    assert matter.stop()["after"] == steps.READ, "and nothing says what was verified"


def test_a_saved_account_that_fails_its_check_is_never_planned_on(served):
    matter = Matter(served, writes=[account(), account()])
    matter.send()
    matter.to(steps.OFFER)
    saved = matter.held()
    saved["steps"]["understood"]["plan"]["proposal"]["understanding"]["facts"][0]["advocate_words"] = "Words that nobody sent."
    stored, = served.store.list_for(OWNER).matters
    save_waiting(served.store, stored, saved)
    before = len(matter.calls)
    matter.say("Please go on.", kind="information")
    form, = matter.forms("core_intake_draft", before)
    assert "remove" not in form["properties"], "it is read from the whole conversation again"
    assert [item["fact"] for item in matter.understood["facts"]] == [KIRAN, LATA]
