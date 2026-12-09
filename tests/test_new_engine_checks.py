"""Code's checks of each message to the advocate and the corrections after them (Revamped build plan R5.1, R5.2, R5.4, R5.6,
R5.7; D506-D509; 9 Dec 2026), offline.

Phase 1: the checks alone - each fault planted and good work passed. Phase 2: the checks in the lead - on by default, a message
sent back with nothing kept, one count of corrections shared with the review, points still failing held back with the review
reading the message as it will be shown, and Continue recording the checks once. Slice 2 (R5.3, R5.5): names, amounts, dates and
workings. R5.9 (D512): every dispute the advocate confirmed covered by the full advice - counted, handed back once, then named.
R4.7 (D517): each question checked for a link, a request for a secret and a repeat; one still failing taken out whole."""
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
    TODAY,
    Library,
    Scripted,
    advice,
    entry,
    findings,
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


def failures(message, **given):
    given.setdefault("law", LAW)
    return checks.run(message, places=PLACES, today=TODAY, **given)


def found(text, **given):
    return [(failure["check"], failure["words"], failure["fault"]) for failure in failures({"advice": text}, **given)]


# ---------------------------------------------------------------------------------------------------------------- phase 1


def test_a_label_must_be_law_put_before_the_lead_or_a_page_or_message_held_and_read():
    text = "Notice [P1] and [J1, paragraph 12]; the lease [D1]; the advocate [M1]; [sic]. See [P9], [D7] and [D2]."
    assert found(text) == [("citation", "[P9]", words.LABEL_NOT_GIVEN.format(label="P9")),
                           ("citation", "[D7]", words.LABEL_NOT_HELD.format(label="D7")),
                           ("citation", "[D2]", words.PAGE_NOT_READ.format(label="D2"))]
    assert found("Notice [P1].", law={}) == [("citation", "[P1]", words.LABEL_NOT_GIVEN.format(label="P1"))]


def test_a_message_the_advocate_sent_while_nm_worked_may_be_cited_and_a_label_field_is_a_citation():
    assert found("As you said [M2].", arrived=[{"label": "M2", "text": "The tenant paid half."}]) == []
    assert found("As you said [M2].") == [("citation", "[M2]", words.LABEL_NOT_HELD.format(label="M2"))]
    short = {"passages": [{"label": "P1", "says": "Notice."}, {"label": "[J1]", "says": "A wrong month."},
                          {"label": "J9", "says": "Memory."}]}
    assert [(each["words"], each["fault"]) for each in failures(short)] == [("J9", words.LABEL_NOT_GIVEN.format(label="J9"))]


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
    return [failure["fault"] for failure in failures({"time_limits": [one]})]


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


def test_a_time_limit_in_the_full_advice_is_found_where_it_is():
    message = {"disputes": [{"dispute": "X1", "time_limits": [GOOD]}, {"dispute": "X2", "time_limits": [limit(days_left=0)]}]}
    failure, = failures(message)
    assert failure["path"] == ["disputes", 1, "time_limits", 0] and failure["step"] == "Reply to the notice"


@pytest.mark.parametrize("text, dates", [
    ("03/04/2024", {date(2024, 4, 3)}), ("03.04.2024", {date(2024, 4, 3)}), ("03-04-2024", {date(2024, 4, 3)}),
    ("03/04/24", {date(2024, 4, 3)}), ("3rd April, 2024", {date(2024, 4, 3)}), ("the 3rd day of April 2024", {date(2024, 4, 3)}),
    ("April 3, 2024", {date(2024, 4, 3)}), ("3-Apr-24", {date(2024, 4, 3)}), ("2024-04-03", {date(2024, 4, 3)}),
    ("31/02/2024", set()), ("Rs. 5,00,000/- on 1.2.2024", {date(2024, 2, 1)}),
])
def test_dates_are_read_in_the_forms_english_papers_in_india_use_day_first(text, dates):
    assert checks.dates_in(text) == dates


def test_nms_own_code_words_and_identifiers_do_not_reach_the_advocate():
    text = ("The dispute_findings and why_no_findings fields, id 1b4e28ba-2fa1-11d2-883f-0016d3cca427 and paper doc-7f3a91. "
            "The case file and the findings [P1] are fine.")
    assert [each[1] for each in found(text)] == ["dispute_findings", "why_no_findings", "1b4e28ba-2fa1-11d2-883f-0016d3cca427",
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


def says(text, **change):
    name, data = findings()
    return name, {**data, "law_and_facts": text, **change}


def lead(model, *, reviewer=None, work=None, **given):
    saved = []

    def send(*, kind, message, case_file, law, arrived, earlier, offered, coverage=None, work=None):
        return review.run(reviewer, MATTER, kind=kind, message=message, case_file=case_file, law=law, arrived=arrived,
                          earlier=earlier, offered=offered, coverage=coverage, today=TODAY, work=work)

    tools = LibraryTools(Held(provision=[Result("provision", shown=(P1,))]))
    done = lead_engine.run(model, MATTER, work or Work(case_file={"X1": entry("X1")}), library=Library(), reader=tools,
                           review=send if reviewer is not None else None, others=OTHERS, today=TODAY,
                           save=lambda w: saved.append(w.to_json()), **given)
    return done, saved


def test_the_checks_are_on_by_default_and_a_failing_message_goes_back_with_nothing_of_it_kept():
    work, saved = lead(Scripted([READ_P1], [says("Notice is needed [P2].")], [findings()]))
    assert work.messages[3].text == "\n".join([words.CHECKS_FOUND, words.FAULT_IN.format(
        words="[P2]", fault=words.LABEL_NOT_GIVEN.format(label="P2"))])
    after = Work.from_json(saved[1])
    assert after.spoken == [] and after.case_file["X1"]["state"] == "not yet researched" and after.corrections == 1
    assert len(work.spoken) == 1 and work.spoken[0]["data"]["law_and_facts"] == "Notice is needed [P1]."
    assert [(each["round"], len(each["failures"])) for each in work.checks] == [(0, 1), (1, 0)] and work.corrections == 0


def test_a_point_still_failing_after_two_corrections_is_held_back_and_the_review_reads_the_message_as_shown():
    bad_limit = {"step": "Serve notice", "provision": "P1", "working": [
        {"from_date": "2026-12-01", "add": 15, "unit": "days", "to_date": "2026-12-15", "why": "From the notice [M1]."}],
        "last_day": "2026-12-15", "days_left": 6}
    message = says('Notice is needed [P1]. The lease says "rent is due on the first" [M1]. Rent is monthly.',
                   time_limits=[bad_limit])
    reviewer = Scripted(report())
    work, _ = lead(Scripted([READ_P1], [message], [message], [message]), reviewer=reviewer)
    quote = words.QUOTE_NOT_IN.format(labels="M1")
    limit_faults = [words.STEP_DOES_NOT_COME_OUT.format(from_date="2026-12-01", add=15, unit="days", right="2026-12-16",
                                                        to_date="2026-12-15"),
                    words.START_NOT_ON_PAGE.format(date="2026-12-01")]
    shown = work.spoken[0]["data"]
    assert shown["law_and_facts"] == ("Notice is needed [P1]. " + words.CHECK_HELD_BACK.format(fault=quote) + " Rent is monthly.")
    assert shown["time_limits"] == [] and shown["not_put_right"] == [
        words.LIMIT_HELD_BACK.format(step="Serve notice", fault=" ".join(limit_faults))]
    assert [each["placed"] for each in work.spoken[0]["held_back"]] == [True, False, False]
    assert work.messages[-1].text == words.SHOWN_HELD_BACK.format(count=3)
    assert words.CHECK_HELD_BACK.format(fault=quote) in reviewer.seen[0]["prompt"].user and len(reviewer.seen) == 1
    assert [each["round"] for each in work.checks] == [0, 1, 2] and [each["round"] for each in work.reviews] == [2]


def test_the_checks_and_the_review_share_one_count_of_two_corrections():
    fault = ("Notice is needed", "The papers do not show a monthly tenancy.", ["M1"])
    reviewer = Scripted(report(fault), report(fault))
    model = Scripted([READ_P1], [says("Notice is needed [P2].")], [findings()], [findings()])
    work, _ = lead(model, reviewer=reviewer)
    assert len(model.seen) == 4 and len(reviewer.seen) == 2
    assert [each["round"] for each in work.checks] == [0, 1, 2] and [each["round"] for each in work.reviews] == [1, 2]
    assert work.spoken[0]["data"]["law_and_facts"] == words.HELD_BACK.format(fault=fault[1])


def test_a_message_that_only_asks_is_checked_though_not_reviewed():
    ask = ("ask_questions", {"questions": [{**question(), "why": "Time runs from it [D9]."}], "then": "wait", "case_file": []})
    work, _ = lead(Scripted([ask], [("ask_questions", {"questions": [question()], "then": "wait", "case_file": []})]),
                   reviewer=Scripted())
    assert work.messages[1].text.startswith(words.CHECKS_FOUND) and len(work.spoken) == 1 and work.reviews == []


def test_continue_after_a_paused_review_does_not_record_the_checks_twice():
    asked = []

    def send(*, work=None, **given):
        asked.append(work)
        if work is None:
            raise Paused("model_failed", type("Kept", (), {"calls": [], "to_json": lambda self: "{}"})())
        return Review()

    tools = LibraryTools(Held(provision=[Result("provision", shown=(P1,))]))
    model = Scripted([READ_P1], [findings()])
    with pytest.raises(Paused) as paused:
        lead_engine.run(model, MATTER, Work(case_file={"X1": entry("X1")}), library=Library(), reader=tools, review=send,
                        others=OTHERS, today=TODAY)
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
            checks.run({"advice": text}, places={**PLACES, "D4": D4}, law=law, today=TODAY, **given)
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


def test_a_date_a_time_limit_in_the_message_comes_to_may_be_stated_and_a_quoted_amount_is_left_to_the_quotation_check():
    message = {"advice": "The reply is due by 18 May 2024 [D1].", "time_limits": [GOOD]}
    assert [each["check"] for each in checks.run(message, places=PLACES, law=LAW, today=TODAY)] == []
    assert [each["check"] for each in failures({"advice": 'The lease says "Rs. 9" [D1].'})] == ["quotation"]


def test_the_lead_gives_the_checks_the_owners_checked_short_names():
    class Named(Library):
        def short_names(self):
            return SHORT

    tpa_read = ("read_provision", {"act": "The Transfer of Property Act, 1882", "number": "106"})
    tools = LibraryTools(Held(provision=[Result("provision", shown=(TPA,))]))
    model = Scripted([tpa_read], [says("Notice is needed under the TPA [P5].")])
    work = lead_engine.run(model, MATTER, Work(case_file={"X1": entry("X1")}), library=Named(), reader=tools, others=OTHERS,
                           today=TODAY)
    assert work.messages[-1].text == words.SHOWN and len(work.spoken) == 1
    model = Scripted([READ_P1], [says("Notice is needed under the TPA [P1].")], [findings()])
    work = lead_engine.run(model, MATTER, Work(case_file={"X1": entry("X1")}), library=Named(),
                           reader=LibraryTools(Held(provision=[Result("provision", shown=(P1,))])), others=OTHERS, today=TODAY)
    assert work.messages[3].text.startswith(words.CHECKS_FOUND) and "TPA" in work.messages[3].text


def test_a_name_with_of_in_a_party_is_matched_whole():
    union = Shown("J4", "judgment", "Ramesh Kumar v Union of India", (piece("Notice is mandatory.", "5", 5),))
    bank = Shown("J5", "judgment", "Bank of Baroda vs Asha Rao & Anr", (piece("A guarantee is separate.", "9", 9),))
    law = {"P1": to_json(P1), "J4": to_json(union), "J5": to_json(bank)}

    def name_faults(text):
        return [(each["words"], each["fault"]) for each in
                checks.run({"advice": text}, places=PLACES, law=law, today=TODAY) if each["check"] == "name"]

    assert name_faults("In Ramesh Kumar v Union of India [J4] notice was held mandatory.") == []
    assert name_faults("Bank of Baroda v Asha Rao [J5] treats a guarantee apart.") == []
    assert name_faults("In Ramesh Kumar v Union of India [P1] it was so held.") == [
        ("In Ramesh Kumar v Union of India", words.CASE_NOT_CITED.format(name="In Ramesh Kumar v Union of India", labels="J4"))]


def test_a_short_name_written_with_a_year_is_matched_through_the_checked_short_names():
    evidence = Shown("P6", "provision", "The Indian Evidence Act, 1872", (piece("65B. Electronic records."),), locator="s.65B")
    short = {"evidence act": {"as_written": ["Evidence Act"], "checked": True, "acts": [
        {"key": "indian evidence act 1872", "title": "The Indian Evidence Act, 1872", "from": 1872, "to": None}]}}
    law = {"P6": to_json(evidence), "P5": to_json(TPA)}
    assert checks.run({"advice": "Section 65B of the Evidence Act, 1872 [P6] governs."}, places=PLACES, law=law, today=TODAY,
                      aliases=short) == []
    failure, = checks.run({"advice": "Section 65B of the Evidence Act, 1872 [P5] governs."}, places=PLACES, law=law,
                          today=TODAY, aliases=short)
    assert failure["fault"] == words.ACT_NOT_CITED.format(name="Evidence Act, 1872", labels="P5")


def test_an_amount_in_words_is_read_by_its_value_and_signs_are_worked_in_their_order():
    assert named("Arrears are Rupees Three Lakhs Fifty Thousand only [D4].") == [
        ("Rupees Three Lakhs Fifty Thousand only", words.AMOUNT_NOT_IN.format(amount="Rupees Three Lakhs Fifty Thousand only",
                                                                              labels="D4"))]
    assert named("So 10 + 2 \u00d7 3 = 16 days.") == []
    assert named("So Rs. 1,000 + Rs. 500 \u00d7 2 = Rs. 3,000.") == [
        ("Rs. 1,000 + Rs. 500 \u00d7 2 = Rs. 3,000", words.WORKING_WRONG.format(right="Rs. 2,000", written="Rs. 3,000"))]


# ---------------------------------------------------------------------------------------------------------------- R5.9, phase 1

HEADINGS = {"X1": "Rent arrears", "X2": "Subletting", "X3": "Repairs", "X4": "Deposit", "X5": "Eviction"}
POINT = {"requirement": "A month's notice is needed.", "where_it_stands": "None was given.", "who_must_prove": ""}


def worked(dispute, **change):
    return entry(dispute, HEADINGS[dispute], **{"confirmed": True, "state": "findings shown", "why_no_findings": "",
                                                 "requirements": [POINT], **change})


def confirmed(dispute, **change):
    return entry(dispute, HEADINGS[dispute], **{"confirmed": True, **change})


def count(case_file, *parts):
    return {each["dispute"]: each["missing"] for each in checks.coverage(advice(*parts)[1], case_file)}


def test_each_confirmed_dispute_needs_findings_or_a_reason_and_its_own_part_and_others_are_not_counted():
    case_file = {"X1": worked("X1"), "X2": confirmed("X2"), "X3": entry("X3", "Repairs")}
    assert count(case_file, "X1") == {"X1": [], "X2": [words.NO_FINDINGS, words.NO_PART]}
    assert count(case_file, "X1", "X2", "X3") == {"X1": [], "X2": [words.NO_FINDINGS]}
    assert count({"X3": entry("X3", "Repairs")}) == {}, "where the advocate confirmed nothing there is nothing to count"


@pytest.mark.parametrize("change, missing", [
    ({"state": "set aside by the advocate", "why_no_findings": "The advocate set it aside [M1]."}, []),
    ({"state": "waiting for the advocate's answer", "why_no_findings": "It turns on when the notice was served."}, []),
    ({"state": "set aside by the advocate", "why_no_findings": "  "}, [words.NO_FINDINGS]),
    ({"state": "being researched", "why_no_findings": "Still being researched."}, [words.NO_FINDINGS]),
    ({"state": "findings shown", "why_no_findings": ""}, [words.NO_FINDINGS]),
    ({"state": "findings shown", "requirements": [{**POINT, "requirement": " "}]}, [words.NO_FINDINGS]),
    ({"state": "being researched", "requirements": [POINT]}, []),
])
def test_findings_are_a_point_of_what_the_law_requires_and_a_reason_is_a_state_saying_why(change, missing):
    assert count({"X2": confirmed("X2", **change)}, "X2") == {"X2": missing}


@pytest.mark.parametrize("why, missing", [
    ("Taken with X1, the same notice decides it.", []),
    ("Taken with the rent  arrears claim, on the same notice.", []),
    ("Taken with X12.", [words.TAKEN_WITH_NONE]),
    ("Taken with the other one.", [words.TAKEN_WITH_NONE]),
    ("Taken with X3.", [words.TAKEN_WITH_UNWORKED.format(other="Repairs")]),
])
def test_a_dispute_taken_with_another_names_one_that_has_findings_of_its_own(why, missing):
    case_file = {"X1": worked("X1"), "X2": confirmed("X2", state="taken with another dispute", why_no_findings=why),
                 "X3": entry("X3", "Repairs")}
    assert count(case_file, "X1", "X2")["X2"] == missing


def test_two_disputes_taken_each_with_the_other_are_neither_covered_and_a_group_needs_findings_for_each():
    taken = {"state": "taken with another dispute"}
    case_file = {"X1": confirmed("X1", **taken, why_no_findings="Taken with X2."),
                 "X2": confirmed("X2", **taken, why_no_findings="Taken with X1.")}
    assert count(case_file, "X1", "X2") == {"X1": [words.TAKEN_WITH_UNWORKED.format(other="Subletting")],
                                            "X2": [words.TAKEN_WITH_UNWORKED.format(other="Rent arrears")]}
    group = {"X1": worked("X1", worked_with=["X2"]), "X2": confirmed("X2", worked_with=["X1"], state="being researched")}
    assert count(group, "X1", "X2") == {"X1": [], "X2": [words.NO_FINDINGS]}


def test_a_part_in_the_advice_has_advice_written_in_it_and_the_reasons_are_the_case_files_own_states():
    name, data = advice("X1")
    data["disputes"][0]["advice"] = " "
    assert [each["missing"] for each in checks.coverage(data, {"X1": worked("X1")})] == [[words.NO_PART]]
    assert set(checks.REASONS) <= set(words.STATES)


# ---------------------------------------------------------------------------------------------------------------- R5.9, phase 2


def covered(model, case_file, **given):
    given.setdefault("checked", False)
    return lead(model, work=Work(case_file=case_file), **given)


def test_five_confirmed_and_four_in_the_advice_goes_back_once_naming_the_fifth_and_then_is_shown():
    case_file = {label: worked(label) for label in HEADINGS}
    model = Scripted([advice("X1", "X2", "X3", "X4")], [advice("X1", "X2", "X3", "X4", "X5")])
    work, saved = covered(model, case_file)
    assert work.messages[1].text == "\n".join([words.NOT_COVERED_BACK, words.DISPUTE_COUNTED.format(
        dispute="X5", heading="Eviction", what=words.NO_PART)])
    assert Work.from_json(saved[0]).spoken == [] and work.messages[3].text == words.SHOWN and work.waiting
    assert len(work.spoken) == 1 and "not_put_right" not in work.spoken[0]["data"]
    assert [each["handed_back"] for each in work.coverage] == [True, False] and work.corrections == 0


def test_still_not_covered_it_is_shown_with_a_plain_line_naming_the_dispute_by_its_heading():
    model = Scripted([advice("X1")], [advice("X1")])
    work, _ = covered(model, {"X1": worked("X1"), "X2": confirmed("X2")})
    assert work.messages[3].text == words.SHOWN and len(work.spoken) == 1
    assert work.spoken[0]["data"]["not_put_right"] == [words.NOT_COVERED.format(
        heading="Subletting", missing="; ".join([words.NO_FINDINGS, words.NO_PART]))]
    assert [each["handed_back"] for each in work.coverage] == [True, False]


def test_a_dispute_set_aside_with_its_reason_passes_and_a_group_with_findings_for_one_goes_back():
    set_aside = confirmed("X2", state="set aside by the advocate", why_no_findings="The advocate set it aside [M1].")
    work, _ = covered(Scripted([advice("X1", "X2")]), {"X1": worked("X1"), "X2": set_aside})
    assert work.messages[1].text == words.SHOWN and [each["handed_back"] for each in work.coverage] == [False]
    group = {"X1": worked("X1", worked_with=["X2"]), "X2": confirmed("X2", worked_with=["X1"], state="being researched")}
    work, _ = covered(Scripted([advice("X1", "X2")], [advice("X1", "X2")]), group)
    assert work.messages[1].text.endswith(words.DISPUTE_COUNTED.format(dispute="X2", heading="Subletting",
                                                                       what=words.NO_FINDINGS))


def test_a_confirmed_dispute_stays_confirmed_whatever_a_later_entry_says():
    name, data = advice("X1")
    data["case_file"] = [entry("X2", "Subletting", confirmed=False)]
    work, _ = covered(Scripted([(name, data)], [(name, data)]), {"X1": worked("X1"), "X2": confirmed("X2")})
    assert work.messages[1].text.startswith(words.NOT_COVERED_BACK) and "X2 (Subletting)" in work.messages[1].text
    assert work.case_file["X2"]["confirmed"] is True and work.spoken[0]["data"]["not_put_right"]


def test_the_review_is_given_codes_count_and_what_was_handed_back_and_never_reviews_an_advice_handed_back():
    set_aside = confirmed("X2", state="set aside by the advocate", why_no_findings="The advocate set it aside [M1].")
    reviewer = Scripted(report())
    work, _ = covered(Scripted([advice("X1")], [advice("X1", "X2")]), {"X1": worked("X1"), "X2": set_aside},
                      reviewer=reviewer)
    assert len(reviewer.seen) == 1 and work.messages[3].text == words.SHOWN
    sent = reviewer.seen[0]["prompt"].user
    assert words.COVERAGE_FOR_REVIEW.format(lines="\n".join([
        words.DISPUTE_COUNTED.format(dispute="X1", heading="Rent arrears",
                                     what="; ".join([words.COUNTED_FINDINGS, words.COUNTED_PART])),
        words.DISPUTE_COUNTED.format(dispute="X2", heading="Subletting", what="; ".join([
            words.COUNTED_REASON.format(reason="set aside by the advocate", why="The advocate set it aside [M1]"),
            words.COUNTED_PART]))])) in sent
    assert words.HANDED_BACK_FOR_REVIEW.format(disputes="X2 (Subletting)") in sent
    assert sent.index(words.COVERAGE_FOR_REVIEW[:40]) < sent.index("The lead's full advice")


def test_the_count_comes_before_codes_other_checks_so_neither_is_spent_on_an_advice_handed_back():
    def bad(*disputes):
        name, data = advice(*disputes)
        data["disputes"][0]["advice"] = "Notice is needed [P9]."
        return name, data

    model = Scripted([bad("X1")], [bad("X1", "X2")], [advice("X1", "X2")])
    work, _ = covered(model, {"X1": worked("X1"), "X2": worked("X2")}, checked=True)
    assert work.messages[1].text.startswith(words.NOT_COVERED_BACK) and work.messages[3].text.startswith(words.CHECKS_FOUND)
    assert work.messages[5].text == words.SHOWN and [each["round"] for each in work.checks] == [0, 1]
    assert [(each["round"], each["handed_back"]) for each in work.coverage] == [(0, True), (0, False), (1, False)]


def test_continue_after_a_paused_review_of_the_full_advice_does_not_count_it_twice():
    asked = []

    def send(*, work=None, **given):
        asked.append(given["coverage"])
        if work is None:
            raise Paused("model_failed", type("Kept", (), {"calls": [], "to_json": lambda self: "{}"})())
        return Review()

    model = Scripted([advice("X1")])
    start = Work(case_file={"X1": worked("X1")})
    with pytest.raises(Paused) as paused:
        lead_engine.run(model, MATTER, start, library=Library(), review=send, others=OTHERS, today=TODAY, checked=False)
    kept = Work.from_json(paused.value.work.to_json())
    done = lead_engine.run(model, MATTER, kept, library=Library(), review=send, others=OTHERS, today=TODAY, checked=False)
    assert len(done.coverage) == 1 and len(done.spoken) == 1 and asked[0] == asked[1] and asked[0]["handed_back"] == []


# ---------------------------------------------------------------------------------------------------------------- R4.7 (D517)


def asks(*changes, key="questions"):
    return {key: [{**question(), **change} for change in changes]}


def question_faults(message, **given):
    return [(each["fault"], each["path"]) for each in failures(message, **given) if each["check"] == "question"]


@pytest.mark.parametrize("change", [
    {"question": "Can you send the lease from www.example.in?"},
    {"why": "The registry copy is at https://example.in/lease."},
    {"choices": ["Served by hand", "Send me the OTP the bank sent"]},
    {"would_assume": "That you will share your password with NM."},
    {"question": "What is the card number used for the deposit?"},
])
def test_a_question_never_carries_a_link_or_asks_for_a_secret_in_any_of_its_words(change):
    assert question_faults(asks(change)) == [(words.QUESTION_UNSAFE, ["questions", 0])]


def test_a_good_question_passes_and_a_case_files_legal_question_is_not_one_asked():
    assert question_faults(asks({}, {"question": "Who holds the original lease?"}, key="need_from_you")) == []
    assert question_faults({"case_file": [entry("X1", question="Is a password a document?")]}) == []
    assert [item for _, item in checks.questions_in({"questions": [{"dispute": "X1"}], "need_from_you": ["loose"]})] == []


def test_a_question_asked_before_or_twice_in_the_message_goes_back_its_words_evened():
    assert question_faults(asks({}), asked=["WHEN was the notice   served"]) == [(words.QUESTION_ASKED_BEFORE, ["questions", 0])]
    assert question_faults(asks({}, {"question": "When was the notice served ?"}, key="need_from_you")) == [
        (words.QUESTION_TWICE, ["need_from_you", 1])]
    assert question_faults(asks({}), asked=["When was the notice sent?"]) == []
    assert checks.asked_in([{"data": asks({})}, {"data": {**asks({"question": "Who pays?"}, key="need_from_you"),
                                                            "case_file": [entry("X1")]}}]) == [
        "When was the notice served?", "Who pays?"]


def only_asks(*items):
    return "ask_questions", {"questions": [{**question(), **item} for item in items], "then": "wait", "case_file": []}


def test_a_question_still_failing_after_two_corrections_is_taken_out_whole_and_named_and_was_never_asked():
    bad = {"question": "What is your client's net-banking password?", "choices": ["I will send it"]}
    good = {"question": "Who holds the original lease?"}
    model = Scripted([READ_P1], [only_asks(bad, good)], [only_asks(bad, good)], [only_asks(bad, good)])
    work, _ = lead(model)
    told = "\n".join([words.CHECKS_FOUND, words.FAULT_IN.format(words=bad["question"], fault=words.QUESTION_UNSAFE)])
    assert [message.text for message in work.messages if message.text.startswith(words.CHECKS_FOUND)] == [told, told]
    shown = work.spoken[0]
    assert [item["question"] for item in shown["data"]["questions"]] == [good["question"]]
    assert shown["data"]["not_put_right"] == [words.QUESTION_HELD_BACK.format(fault=words.QUESTION_UNSAFE)]
    assert [(each["check"], each["placed"]) for each in shown["held_back"]] == [("question", False)]
    assert shown["written"]["questions"][0]["question"] == bad["question"], "as written, it is kept for the record"
    assert checks.asked_in(work.spoken) == [good["question"]] and work.waiting


def test_a_question_asked_earlier_in_the_turn_or_in_an_earlier_turn_goes_back_to_the_lead():
    asked_then = says("Notice is needed [P1].", need_from_you=[question()], then="go on")
    model = Scripted([READ_P1], [asked_then], [only_asks({})], [only_asks({"question": "Who holds the original lease?"})])
    work, _ = lead(model)
    assert [message.text for message in work.messages if message.text.startswith(words.CHECKS_FOUND)] == [
        "\n".join([words.CHECKS_FOUND, words.FAULT_IN.format(words=question()["question"], fault=words.QUESTION_ASKED_BEFORE)])]
    assert [spoken["kind"] for spoken in work.spoken] == ["dispute_findings", "ask_questions"]
    earlier, _ = lead(Scripted([only_asks({})], [only_asks({"question": "Who holds the original lease?"})]),
                      asked_before=["When was the notice served?"])
    assert earlier.messages[1].text.endswith(words.QUESTION_ASKED_BEFORE) and len(earlier.spoken) == 1
