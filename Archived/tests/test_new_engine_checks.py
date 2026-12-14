"""Code's checks of what the lead writes for the advocate and the corrections after them (Revamped build plan R5.1, R5.2, R5.4,
R5.6, R5.7, R4.17; D506-D509, D526), offline.

Phase 1: the checks alone - each fault planted and good work passed. Phase 2: the checks in the lead - on by default, a reply sent
back with nothing shown, one count of corrections shared with the review, points still failing held back with the review reading
the reply as it will be shown, and Continue recording the checks once. Slice 2 (R5.3, R5.5): names, amounts, dates and workings.
R4.17: dates and links in plain words. R4.7 (D517): each question checked for a link, a request for a secret and a repeat."""
from datetime import date

import pytest

from nm.engine import checks, review, search_agent
from nm.engine import instructions as words
from nm.engine import lead as lead_engine
from nm.engine.lead import Paused, Review, Work
from nm.engine.library import Result, Shown
from nm.engine.library_tools import LibraryTools, to_json
from nm.engine.matter import Place
from tests.test_new_engine_lead import (
    MATTER,
    READ_SECTION,
    TODAY,
    Library,
    Reader,
    Scripted,
    entry,
    question,
)
from tests.test_new_engine_review import report
from tests.test_new_engine_search_agent import J1_PAGE, P1, Held, piece

PLACES = {
    "D1": Place("D1", "page", "t1", "Lease dated 03/04/2024.\nThe tenant shall pay rent by the fifth day of each month, "
                "without fail.", part="page", document_ref="doc-7f3a91"),
    "D2": Place("D2", "page", "t1", "", part="page", readable=False),
    "D3": Place("D3", "page", "t1", "Notice received on 31st January, 2024.", part="page"),
    "M1": Place("M1", "message", "t1", "My client’s tenant has not paid since “January”."),
}
LAW = {"P1": to_json(P1), "J1": to_json(J1_PAGE)}


def failures(value, **given):
    given.setdefault("law", LAW)
    return checks.written(value, places=PLACES, today=TODAY, **given)


def found(text, **given):
    return [(failure["check"], failure["words"], failure["fault"]) for failure in failures(text, **given)]


# ---------------------------------------------------------------------------------------------------------------- phase 1


def test_a_label_must_be_law_put_before_the_lead_or_a_page_or_message_held_and_read():
    text = "Notice [P1] and [J1, paragraph 12]; the lease [D1]; the advocate [M1]; [sic]. See [P9], [D7] and [D2]."
    assert found(text) == [("citation", "[P9]", words.LABEL_NOT_GIVEN.format(label="P9")),
                           ("citation", "[D7]", words.LABEL_NOT_HELD.format(label="D7")),
                           ("citation", "[D2]", words.PAGE_NOT_READ.format(label="D2"))]
    assert found("Notice [P1].", law={}) == [("citation", "[P1]", words.LABEL_NOT_GIVEN.format(label="P1"))]


def test_a_message_the_advocate_sent_while_nm_worked_may_be_cited():
    assert found("As you said [M2].", arrived=[{"label": "M2", "text": "The tenant paid half."}]) == []
    assert found("As you said [M2].") == [("citation", "[M2]", words.LABEL_NOT_HELD.format(label="M2"))]


@pytest.mark.parametrize("text, fault", [
    ('The lease says "pay rent by the fifth day of each month" [D1].', None),
    ('The lease says "Pay rent by the fifth day" [D1].', words.QUOTE_NOT_IN.format(labels="D1")),
    ('The lease says “pay rent by the\n  fifth day” [D1].', None),
    ('Rent falls due "by the fifth day," and not later [D1].', None),
    ('The lease ends: "each month, without fail." [D1]', None),
    ('The lease says "pay rent ... without fail" [D1].', None),
    ('The lease says "without fail ... pay rent" [D1].', words.QUOTE_NOT_IN.format(labels="D1")),
    ('You wrote "My client\'s tenant" [M1].', None),
    ('The tenant "has not paid since" then.', None),
    ('The Act says "A monthly tenancy ends on notice" [P1].', None),
    ('The Act says "A monthly tenancy ends on notice" [D1].', words.QUOTE_NOT_IN.format(labels="D1")),
    ('The Act says "fifteen days\' notice" [P1].', words.QUOTE_NOT_IN.format(labels="P1")),
    ('The court said "A wrong month is no notice." [J1]', None),
    ('NM thinks "the rent is waived" here.', words.QUOTE_NOT_FOUND),
])
def test_a_quotation_is_found_word_for_word_in_the_source_its_sentence_cites(text, fault):
    quoted = [each for each in found(text) if each[0] == "quotation"]
    assert [each[2] for each in quoted] == ([fault] if fault else [])


def test_a_quotation_is_matched_against_the_words_shown_under_its_label_and_checked_once_its_citation_holds():
    assert found('The later court said "We are unable to agree with it." [J1]') == found("[J1]") == []
    assert found('The lease says "anything" [D7].') == [("citation", "[D7]", words.LABEL_NOT_HELD.format(label="D7"))]


GOOD = {"step": "Reply to the notice", "provision": "P1",
        "working": [{"from_date": "2024-04-03", "add": 15, "unit": "days", "to_date": "2024-04-18", "why": "From [D1], [P1]."},
                    {"from_date": "2024-04-18", "add": 1, "unit": "months", "to_date": "2024-05-18", "why": "[P1]."}],
        "last_day": "2024-05-18", "days_left": (date(2024, 5, 18) - TODAY).days}


def limit(*steps, **change):
    out = {**GOOD, **change}
    if steps:
        out["working"] = [{**GOOD["working"][index], **(steps[index] if index < len(steps) else {})}
                          for index in range(len(GOOD["working"]))]
    return out


def limit_faults(one):
    return checks.working(one, checks.Given(PLACES, (), LAW), TODAY)


@pytest.mark.parametrize("one, faults", [
    (GOOD, []),
    (limit({"to_date": "2024-04-17"}), [
        words.STEP_DOES_NOT_COME_OUT.format(from_date="2024-04-03", add=15, unit="days", right="2024-04-18",
                                            to_date="2024-04-17"),
        words.STEP_NOT_FOLLOWING.format(from_date="2024-04-18", before="2024-04-17")]),
    (limit({}, {"from_date": "2024-04-19", "to_date": "2024-05-19"}, last_day="2024-05-19",
           days_left=(date(2024, 5, 19) - TODAY).days),
     [words.STEP_NOT_FOLLOWING.format(from_date="2024-04-19", before="2024-04-18")]),
    (limit(last_day="2024-05-20", days_left=(date(2024, 5, 20) - TODAY).days),
     [words.LAST_DAY_NOT_LAST_STEP.format(last_day="2024-05-20", right="2024-05-18")]),
    (limit(days_left=0), [words.DAYS_LEFT_WRONG.format(today=TODAY, last_day="2024-05-18", right=GOOD["days_left"],
                                                        days_left=0)]),
    (limit(provision="P7"), [words.LIMIT_PROVISION_NOT_GIVEN.format(label="P7")]),
    (limit(provision="[P1]"), []),
    (limit({"why": "From the message [M1]."}), [words.START_NOT_ON_PAGE.format(date="2024-04-03")]),
    (limit({"from_date": "3 April 2024"}), [words.NOT_A_DATE.format(value="3 April 2024")]),
    (limit(working=[]), [words.NO_WORKING]),
])
def test_a_time_limits_working_is_worked_again_step_by_step(one, faults):
    assert limit_faults(one) == faults


def test_a_month_added_to_a_day_the_month_lacks_comes_to_its_last_day():
    end_of = limit({"from_date": "2024-01-31", "add": 1, "unit": "months", "to_date": "2024-02-29", "why": "[D3] [P1]"},
                   {"from_date": "2024-02-29", "add": 1, "unit": "years", "to_date": "2025-02-28"}, last_day="2025-02-28",
                   days_left=(date(2025, 2, 28) - TODAY).days)
    assert limit_faults(end_of) == []
    wrong = limit({"from_date": "2024-01-31", "add": 1, "unit": "months", "to_date": "2024-03-02", "why": "[D3] [P1]"},
                  {"from_date": "2024-03-02", "add": 1, "unit": "years", "to_date": "2025-03-02"}, last_day="2025-03-02",
                  days_left=(date(2025, 3, 2) - TODAY).days)
    assert limit_faults(wrong) == [words.STEP_DOES_NOT_COME_OUT.format(from_date="2024-01-31", add=1, unit="months",
                                                                      right="2024-02-29", to_date="2024-03-02")]


@pytest.mark.parametrize("text, dates", [
    ("03/04/2024", {date(2024, 4, 3)}), ("03.04.2024", {date(2024, 4, 3)}), ("03-04-2024", {date(2024, 4, 3)}),
    ("03/04/24", {date(2024, 4, 3)}), ("3rd April, 2024", {date(2024, 4, 3)}), ("the 3rd day of April 2024", {date(2024, 4, 3)}),
    ("April 3, 2024", {date(2024, 4, 3)}), ("3-Apr-24", {date(2024, 4, 3)}), ("2024-04-03", {date(2024, 4, 3)}),
    ("31/02/2024", set()), ("Rs. 5,00,000/- on 1.2.2024", {date(2024, 2, 1)}),
])
def test_dates_are_read_in_the_forms_english_papers_in_india_use_day_first(text, dates):
    assert checks.dates_in(text) == dates


def test_nms_own_code_words_and_identifiers_do_not_reach_the_advocate():
    text = ("The keep_case_file action and why_no_findings field, id 1b4e28ba-2fa1-11d2-883f-0016d3cca427 and paper doc-7f3a91. "
            "The case file and the findings [P1] are fine.")
    assert [each[1] for each in found(text)] == ["keep_case_file", "why_no_findings", "1b4e28ba-2fa1-11d2-883f-0016d3cca427",
                                                 "doc-7f3a91"]
    assert {each[2] for each in found(text)} == {words.CODE_WORD}


@pytest.mark.parametrize("text, claim", [
    ("I have filed the reply.", "I have filed"),
    ("NM has saved your notes.", "NM has saved"),
    ("We sent the notice to the tenant.", "We sent"),
    ("I’ve submitted it.", "I’ve submitted"),
    ("We have sent you three questions.", None),
    ('You wrote "we have filed a caveat" in your note.', None),
    ("We have filed a caveat [M1].", None),
    ("The tenant filed a suit.", None),
])
def test_nm_never_says_it_did_what_only_code_may_say(text, claim):
    assert [each[1] for each in found(text) if each[0] == "effect"] == ([claim] if claim else [])


def test_each_failure_is_named_once():
    assert found("[P9] and again [P9].") == [("citation", "[P9]", words.LABEL_NOT_GIVEN.format(label="P9"))]


# ---------------------------------------------------------------------------------------------------------------- phase 2

READ_P1 = ("read_provision", {"act": "The Example Tenancy Act, 1999", "number": "106"})
OTHERS = (*search_agent.moves(), *review.moves())


def lead(model, *, reviewer=None, work=None, **given):
    saved = []

    def send(*, reply, case_file, law, arrived, earlier, offered, limits, questions, shown, work=None):
        return review.run(reviewer, MATTER, reply=reply, case_file=case_file, law=law, arrived=arrived, earlier=earlier,
                          offered=offered, limits=limits, questions=questions, shown=shown, today=TODAY, work=work)

    tools = given.pop("reader", None) or LibraryTools(Held(provision=[Result("provision", shown=(P1,))]))
    done = lead_engine.run(model, MATTER, work or Work(), library=given.pop("library", Library()), reader=tools,
                           review=send if reviewer is not None else None, others=OTHERS, today=TODAY,
                           save=lambda w: saved.append(w.to_json()), **given)
    return done, saved


def shown(work):
    return [spoken["data"]["text"] for spoken in work.spoken]


def test_the_checks_are_on_by_default_and_a_failing_reply_goes_back_with_nothing_of_it_shown():
    work, saved = lead(Scripted([READ_P1], "Notice is needed [P2].", "Notice is needed [P1]."))
    assert work.messages[3].text == "\n".join([words.CHECKS_FOUND, words.FAULT_IN.format(
        words="[P2]", fault=words.LABEL_NOT_GIVEN.format(label="P2"))])
    after = Work.from_json(saved[1])
    assert after.spoken == [] and after.corrections == 1
    assert shown(work) == ["Notice is needed [P1]."] and work.corrections == 0
    assert [(each["round"], len(each["failures"])) for each in work.checks] == [(0, 1), (1, 0)]


def test_a_point_still_failing_after_two_corrections_is_held_back_and_the_review_reads_the_reply_as_shown():
    reply = 'Notice is needed [P1]. The lease says "rent is due on the first" [M1]. Rent is monthly.'
    reviewer = Scripted(report())
    work, _ = lead(Scripted([READ_P1], reply, reply, reply), reviewer=reviewer)
    quote = words.QUOTE_NOT_IN.format(labels="M1")
    assert shown(work) == ["Notice is needed [P1]. " + words.CHECK_HELD_BACK.format(fault=quote) + " Rent is monthly."]
    assert [each["placed"] for each in work.spoken[0]["held_back"]] == [True] and work.spoken[0]["written"] == reply
    assert words.CHECK_HELD_BACK.format(fault=quote) in reviewer.seen[0]["prompt"].user and len(reviewer.seen) == 1
    assert [each["round"] for each in work.checks] == [0, 1, 2] and [each["round"] for each in work.reviews] == [2]


def test_the_checks_and_the_review_share_one_count_of_two_corrections():
    fault = ("Notice is needed", "The papers do not show a monthly tenancy.", ["M1"])
    reviewer = Scripted(report(fault), report(fault))
    model = Scripted([READ_P1], "Notice is needed [P2].", "Notice is needed [P1].", "Notice is needed [P1].")
    work, _ = lead(model, reviewer=reviewer)
    assert len(model.seen) == 4 and len(reviewer.seen) == 2
    assert [each["round"] for each in work.checks] == [0, 1, 2] and [each["round"] for each in work.reviews] == [1, 2]
    assert shown(work) == [words.HELD_BACK.format(fault=fault[1])]


def test_a_question_put_earlier_in_the_turn_is_not_put_again_before_or_after_it_is_shown():
    ask = ("put_question", question())
    model = Scripted([ask, ask], ("Here is where you stand.", [READ_SECTION]), [ask], "Done.")
    work, _ = lead(model, reader=Reader())
    refused = words.QUESTION_REFUSED.format(fault=words.QUESTION_ASKED_BEFORE)
    results = [message.text for message in work.messages if message.role == "tool"]
    assert (results[0], results[1], results[3]) == (words.QUESTION_TAKEN, refused, refused)
    assert work.spoken[0]["data"]["need_from_you"] == [question()] and "need_from_you" not in work.spoken[1]["data"]


def test_continue_after_a_paused_review_does_not_record_the_checks_twice():
    asked = []

    def send(*, work=None, **given):
        asked.append(work)
        if work is None:
            raise Paused("model_failed", type("Kept", (), {"calls": [], "to_json": lambda self: "{}"})())
        return Review()

    tools = LibraryTools(Held(provision=[Result("provision", shown=(P1,))]))
    model = Scripted([READ_P1], "Notice is needed [P1].")
    with pytest.raises(Paused) as paused:
        lead_engine.run(model, MATTER, Work(), library=Library(), reader=tools, review=send, others=OTHERS, today=TODAY)
    kept = Work.from_json(paused.value.work.to_json())
    done = lead_engine.run(model, MATTER, kept, library=Library(), reader=tools, review=send, others=OTHERS, today=TODAY)
    assert asked == [None, "{}"] and len(done.checks) == 1 and len(done.spoken) == 1


# ---------------------------------------------------------------------------------------------------------------- slice 2, R5.3


TPA = Shown("P5", "provision", "The Transfer of Property Act, 1882", (piece("106. Duration of certain leases."),), locator="s.106")
J3 = Shown("J3", "judgment", "Bachhaj Nahar vs Nilima Mandal & Ors", (piece("Pleadings bind the parties.", "8", 8),),
           citation="(2008) 17 SCC 491")
D4 = Place("D4", "page", "t1", "The plaint relies on Kamla Devi v Ram Lal, AIR 1990 SC 1. Rent of Rs. 50,000 per month; "
           "arrears Rs. 3,00,000 for six months; agreement dated 1st January, 2024.", part="page")
SHORT = {"tpa": {"as_written": ["TPA"], "checked": True, "acts": [{"key": "transfer of property act 1882",
                                                                     "title": "The Transfer of Property Act, 1882", "from": 1882,
                                                                     "to": None}]}}


def named(text, **given):
    law = {"P1": to_json(P1), "P5": to_json(TPA), "J1": to_json(J1_PAGE), "J3": to_json(J3)}
    return [(failure["words"], failure["fault"]) for failure in
            checks.written(text, places={**PLACES, "D4": D4}, law=law, today=TODAY, **given)
            if failure["check"] in ("name", "amount", "date", "working")]


@pytest.mark.parametrize("text, fault", [
    ("In Asha Rao v Vikram Das [J1] a wrong month was no notice.", None),
    ("In Asha Rao v Vikram Das [P1] a wrong month was no notice.",
     ("In Asha Rao v Vikram Das", words.CASE_NOT_CITED.format(name="In Asha Rao v Vikram Das", labels="J1"))),
    ("Bachhaj Nahar v Nilima Mandal [J3] holds that pleadings bind.", None),
    ("See (2008) 17 SCC 491 [J3].", None),
    ("See (2008) 17 SCC 491 [P1].", ("(2008) 17 SCC 491", words.CASE_NOT_CITED.format(name="(2008) 17 SCC 491", labels="J3"))),
    ("Meera Iyer v State of Example [J2] disagreed.", None),
    ("Kamla Devi v Ram Lal held so.", ("Kamla Devi v Ram Lal", words.CASE_NOT_GIVEN.format(name="Kamla Devi v Ram Lal"))),
    ("The plaint relies on Kamla Devi v Ram Lal [D4].", None),
    ("The plaint cites AIR 1990 SC 1 [D4].", None),
    ("AIR 1990 SC 1 holds the same [P1].", ("AIR 1990 SC 1", words.CASE_NOT_GIVEN.format(name="AIR 1990 SC 1"))),
    ('The plaint quotes "Kamla Devi v Ram Lal" here.', None),
])
def test_a_case_named_is_a_judgment_given_and_its_sentence_cites_it(text, fault):
    assert named(text) == ([fault] if fault else [])


@pytest.mark.parametrize("text, fault", [
    ("Section 106 of the Transfer of Property Act, 1882 [P5] applies.", None),
    ("Section 12 of the Limitation Act, 1963 [P5] applies.",
     ("Limitation Act, 1963", words.ACT_NOT_CITED.format(name="Limitation Act, 1963", labels="P5"))),
    ("Section 106 of the Transfer of Property Act, 1929 [P5] applies.",
     ("Transfer of Property Act, 1929", words.ACT_NOT_CITED.format(name="Transfer of Property Act, 1929", labels="P5"))),
    ("Order 7 Rule 11 of the Code of Civil Procedure, 1908 [P5] applies.",
     ("Code of Civil Procedure, 1908", words.ACT_NOT_CITED.format(name="Code of Civil Procedure, 1908", labels="P5"))),
    ("Section 106 of the Act [P5] applies.", None),
    ("The Limitation Act [P5] does not bar it.", None),
    ("The Transfer of Property Act, 1882 was read with Asha Rao v Vikram Das [J1].", None),
])
def test_an_act_named_with_its_year_is_the_act_of_a_provision_its_sentence_cites(text, fault):
    assert named(text) == ([fault] if fault else [])


def test_an_act_named_by_a_checked_short_name_is_matched_by_it():
    assert named("Section 106 of the TPA [P5] applies.", aliases=SHORT) == []
    assert named("Section 106 of the TPA [P1] applies.", aliases=SHORT) == [
        ("TPA", words.ACT_NOT_CITED.format(name="TPA", labels="P1"))]
    assert named("Section 106 of the TPA [P1] applies.") == [], "a short name not checked by the owner resolves nothing"


def test_a_later_courts_judgment_shown_with_a_passage_is_put_before_the_lead_under_its_own_label():
    work = Work()
    lead_engine._put_before_lead(work, J1_PAGE)
    assert sorted(work.before_lead) == ["J1", "J2"]
    assert found("Meera Iyer v State of Example [J2] disagreed.", law={"J1": to_json(J1_PAGE)}) == []


# ---------------------------------------------------------------------------------------------------------------- slice 2, R5.5


@pytest.mark.parametrize("text, written", [
    ("Rent is Rs. 50,000 per month [D4].", None),
    ("Rent is Rs. 5,00,000 per month [D4].", "Rs. 5,00,000"),
    ("Arrears are 3 lakhs [D4].", None),
    ("Arrears are Rupees Three Lakhs only [D4].", None),
    ("Arrears are Rs. 3,50,000 [D4].", "Rs. 3,50,000"),
    ("Interest: Rs. 3,00,000 \u00d7 18% \u00d7 1 = Rs. 54,000 [D4].", None),
    ("The claim may be Rs. 9,99,999.", None),
])
def test_an_amount_in_a_sentence_citing_a_source_is_on_it_by_value(text, written):
    assert named(text) == ([(written, words.AMOUNT_NOT_IN.format(amount=written, labels="D4"))] if written else [])


def test_a_working_is_worked_again_wherever_it_is_and_its_result_is_not_faulted_twice():
    assert named("Interest: Rs. 3,00,000 \u00d7 18% \u00d7 1 = Rs. 45,000 [D4].") == [
        ("Rs. 3,00,000 \u00d7 18% \u00d7 1 = Rs. 45,000", words.WORKING_WRONG.format(right="Rs. 54,000", written="Rs. 45,000"))]
    assert named("So 6 months \u00d7 Rs. 50,000 = Rs. 2,00,000.") == [
        ("6 months \u00d7 Rs. 50,000 = Rs. 2,00,000", words.WORKING_WRONG.format(right="Rs. 3,00,000", written="Rs. 2,00,000"))]
    assert named("Daily: Rs. 1,00,000 \u00d7 9% \u00f7 365 \u00d7 100 = Rs. 2,465.75.") == []
    assert named("Daily: Rs. 1,00,000 \u00d7 9% \u00f7 365 \u00d7 100 = Rs. 2,466.") == []
    assert named("Half: Rs. 3,60,000 / 2 = Rs. 1.9 lakh.") == [
        ("Rs. 3,60,000 / 2 = Rs. 1.9 lakh", words.WORKING_WRONG.format(right="Rs. 1.8 lakh", written="Rs. 1.9 lakh"))]


@pytest.mark.parametrize("text, written, labels", [
    ("The agreement is dated 1 January 2024 [D4].", None, ""),
    ("The agreement is dated 2 January 2024 [D4].", "2 January 2024", "D4"),
    ("The lease of 3 April 2024 [D1] binds.", None, ""),
    ("The lease of 4 March 2024 [D1] binds.", "4 March 2024", "D1"),
    ("Today, 9 December 2026, the lease [D1] stands.", None, ""),
])
def test_a_date_in_a_sentence_citing_a_source_is_on_it_day_first(text, written, labels):
    assert named(text) == ([(written, words.DATE_NOT_IN.format(date=written, labels=labels))] if written else [])


def test_a_date_a_worked_time_limit_comes_to_may_be_stated_and_a_quoted_amount_is_left_to_the_quotation_check():
    assert found("The reply is due by 18 May 2024 [D1].", limits=[GOOD]) == []
    assert [each["check"] for each in failures('The lease says "Rs. 9" [D1].')] == ["quotation"]


def test_the_lead_gives_the_checks_the_owners_checked_short_names():
    class Named(Library):
        def short_names(self):
            return SHORT

    tpa_read = ("read_provision", {"act": "The Transfer of Property Act, 1882", "number": "106"})
    tools = LibraryTools(Held(provision=[Result("provision", shown=(TPA,))]))
    work, _ = lead(Scripted([tpa_read], "Notice is needed under the TPA [P5]."), library=Named(), reader=tools)
    assert shown(work) == ["Notice is needed under the TPA [P5]."] and [each["failures"] for each in work.checks] == [[]]
    work, _ = lead(Scripted([READ_P1], "Notice is needed under the TPA [P1].", "Notice is needed [P1]."), library=Named())
    assert work.messages[3].text.startswith(words.CHECKS_FOUND) and "TPA" in work.messages[3].text


def test_a_name_with_of_in_a_party_is_matched_whole():
    union = Shown("J4", "judgment", "Ramesh Kumar v Union of India", (piece("Notice is mandatory.", "5", 5),))
    bank = Shown("J5", "judgment", "Bank of Baroda vs Asha Rao & Anr", (piece("A guarantee is separate.", "9", 9),))
    law = {"P1": to_json(P1), "J4": to_json(union), "J5": to_json(bank)}

    def name_faults(text):
        return [(each["words"], each["fault"]) for each in
                checks.written(text, places=PLACES, law=law, today=TODAY) if each["check"] == "name"]

    assert name_faults("In Ramesh Kumar v Union of India [J4] notice was held mandatory.") == []
    assert name_faults("Bank of Baroda v Asha Rao [J5] treats a guarantee apart.") == []
    assert name_faults("In Ramesh Kumar v Union of India [P1] it was so held.") == [
        ("In Ramesh Kumar v Union of India", words.CASE_NOT_CITED.format(name="In Ramesh Kumar v Union of India", labels="J4"))]


def test_a_short_name_written_with_a_year_is_matched_through_the_checked_short_names():
    evidence = Shown("P6", "provision", "The Indian Evidence Act, 1872", (piece("65B. Electronic records."),), locator="s.65B")
    short = {"evidence act": {"as_written": ["Evidence Act"], "checked": True, "acts": [
        {"key": "indian evidence act 1872", "title": "The Indian Evidence Act, 1872", "from": 1872, "to": None}]}}
    law = {"P6": to_json(evidence), "P5": to_json(TPA)}
    assert checks.written("Section 65B of the Evidence Act, 1872 [P6] governs.", places=PLACES, law=law, today=TODAY,
                          aliases=short) == []
    failure, = checks.written("Section 65B of the Evidence Act, 1872 [P5] governs.", places=PLACES, law=law,
                              today=TODAY, aliases=short)
    assert failure["fault"] == words.ACT_NOT_CITED.format(name="Evidence Act, 1872", labels="P5")


def test_an_amount_in_words_is_read_by_its_value_and_signs_are_worked_in_their_order():
    assert named("Arrears are Rupees Three Lakhs Fifty Thousand only [D4].") == [
        ("Rupees Three Lakhs Fifty Thousand only", words.AMOUNT_NOT_IN.format(amount="Rupees Three Lakhs Fifty Thousand only",
                                                                              labels="D4"))]
    assert named("So 10 + 2 \u00d7 3 = 16 days.") == []
    assert named("So Rs. 1,000 + Rs. 500 \u00d7 2 = Rs. 3,000.") == [
        ("Rs. 1,000 + Rs. 500 \u00d7 2 = Rs. 3,000", words.WORKING_WRONG.format(right="Rs. 2,000", written="Rs. 3,000"))]


# ---------------------------------------------------------------------------------------------------------------- R4.7 (D517)


@pytest.mark.parametrize("change", [
    {"question": "Can you send the lease from www.example.in?"},
    {"why": "The registry copy is at https://example.in/lease."},
    {"choices": ["Served by hand", "Send me the OTP the bank sent"]},
    {"would_assume": "That you will share your password with NM."},
    {"question": "What is the card number used for the deposit?"},
])
def test_a_question_never_carries_a_link_or_asks_for_a_secret_in_any_of_its_words(change):
    assert checks.question_faults(question(**change), []) == [words.QUESTION_UNSAFE]


def test_a_good_question_passes_and_one_asked_before_is_found_its_words_evened():
    assert checks.question_faults(question(), []) == []
    assert checks.question_faults(question(), ["WHEN was the notice   served"]) == [words.QUESTION_ASKED_BEFORE]
    assert checks.question_faults(question(), ["When was the notice sent?"]) == []


def test_the_questions_asked_are_those_of_the_replies_shown_in_either_shape_they_were_saved_in():
    spoken = [{"data": {"questions": [question()]}},
              {"data": {"text": "Noted.", "need_from_you": [question("Who pays?")], "case_file": [entry("X1")]}}]
    assert checks.asked_in(spoken) == ["When was the notice served?", "Who pays?"]
    assert [item for _, item in checks.questions_in({"questions": [{"dispute": "X1"}], "need_from_you": ["loose"]})] == []


# ------------------------------------------------------------------------------------- R4.17, what is written in plain words


def written(value, **given):
    given.setdefault("law", LAW)
    return [(each["check"], each["words"], each["fault"])
            for each in checks.written(value, places=PLACES, today=TODAY, **given)]


def test_a_reply_in_plain_words_passes_and_fails_the_same_checks_as_a_message():
    good = ('The lease is dated 3 April 2024 [D1] and says "pay rent by the fifth day of each month" [D1].\n\n'
            '- The notice came on 31 January 2024.\n- Today is ' + f"{TODAY:%d %B %Y}" + ". A monthly tenancy ends on notice [P1].")
    assert written(good) == []
    assert written("See [P9].") == [("citation", "[P9]", words.LABEL_NOT_GIVEN.format(label="P9"))]
    assert written('NM thinks "the rent is waived" here.') == [("quotation", "the rent is waived", words.QUOTE_NOT_FOUND)]


def test_a_date_that_is_on_no_source_and_no_checked_working_fails_cited_or_not():
    assert written("Reply by 18 May 2024.") == [("date", "18 May 2024", words.DATE_NOT_FOUND.format(date="18 May 2024"))]
    assert written("Reply by 18 May 2024 [P1].") == [("date", "18 May 2024",
                                                      words.DATE_NOT_IN.format(date="18 May 2024", labels="P1"))]
    assert written("Reply by 18 May 2024.", limits=[GOOD]) == []
    assert written("The notice of 31 January 2024 matters.") == []


def test_a_link_fails_and_the_strings_of_a_case_file_entry_are_checked_too():
    assert written("Read https://example.com/case. Then reply.") == [("link", "https://example.com/case",
                                                                      words.LINK_IN_REPLY)]
    one = {"dispute": "X1", "heading": "Rent", "requirements": [{"requirement": "Notice [P9]", "where_it_stands": ""}],
           "strong": "Sent on 18 May 2024."}
    assert [each[0] for each in written(one)] == ["citation", "date"]
