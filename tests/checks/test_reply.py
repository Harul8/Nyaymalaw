"""Each check catches its fault, and correct replies pass (docs/03_design/part-08-checks.md, section 7).

CR-06, the owner's word of 23 December 2026 (docs/nm_flow_agreed.md, C1 to C8), governs what is a fault here: code is certain only where a label
stands for nothing, quoted words are in nothing NM has, or a count does not come out. All else is a doubt, for the independent reader alone, and
nothing but what may never be shown is taken out of a reply. Where an earlier expectation gave way to that, it is named beside the new one.
"""
from types import SimpleNamespace

import pytest

from nm import matter_store
from nm.checks import Checks
from nm.shared import identifiers
from nm.shared.failures import Failure
from standins import matter_store as standin_store

SECTION = ("12. Ending a lease.\n(1) A notice ending a lease must be in writing, and the word \u201cwriting\u201d includes print.\n"
           "(2) The lessor\u2019s agent may give it.")
PARAGRAPH = "17. We hold that a notice sent by email is in writing. The contrary view is overruled."


class Matter:
    def __init__(self):
        self.store = matter_store.asked_by_card(standin_store.make())
        self.account = identifiers.new("user")
        self.matter = self.store.send(expected_revision=0, account=self.account, matter="new", words="The notice came by email on 3 March 2025.",
                                      request=identifiers.new("request"))["matter"]
        self.store.give_out(**self.whose, library="v1", passages=[
            {"kind": "P", "document": "LEASES_12", "points_to": "The Leases Act, 1901, section 12", "words": SECTION},
            {"kind": "J", "document": "RAMAYYA", "place": "17", "points_to": "K. Ramayya vs Sitamma (Supreme Court of India, 1999), paragraph 17",
             "words": PARAGRAPH}])
        self.checks = Checks(self.store)

    @property
    def whose(self):
        return {"account": self.account, "matter": self.matter}

    def faults(self, words):
        return self.checks.check(**self.whose, words=words)["faults"]

    def doubts(self, words):
        return self.checks.check(**self.whose, words=words)["doubts"]

    def left(self, words):
        return self.checks.withhold(**self.whose, words=words)["words"]


@pytest.fixture(scope="module")
def matter():
    return Matter()


@pytest.mark.parametrize("words", [
    "The notice is good.", "The notice is good [P1].", "Both say so [P1, J1.17]. So do you [M1].",
    'It "must be in writing" [P1].', "It \u201cmust be in writing\u201d [P1].", 'It "must be in writing." [P1]', 'It "must be in writing," as section 12 says [P1].',
    'It "must  be\nin **writing**" [P1].', 'The agent: "The lessor\'s agent may give it." [P1] That settles it.',
    'It "must be in writing" and "The lessor\'s agent may give it" [P1].', 'You said that it "came by email" [M1].',
    'The Court held "that a notice sent by email is in writing" [P1][J1.17].', 'The Court: "We hold \u2026 is in writing." [J1.17]',
    "> We hold that a notice sent by email is in writing. [J1.17]", "The Court said:\n\n> We hold that a notice\n> sent by email is in writing.\n\n[J1.17]",
    '> "We hold that a notice sent by email is in writing." [J1.17]',
    "> (1) A notice ending a lease must be in writing, and the word \"writing\" includes print.\n> [P1]",
    'See K. Ramayya v. State, which says "in writing" in para. 17 of the report of Rs. 5 [J1.17].',
    "| Point | Source |\n|---|---|\n| It \"must be in writing\" [P1] | section 12 |",
    # Before CR-06 these were faults: words beside a label, a capital letter, and true words of the matter's own with no label straight after them.
    "It is good [P1, section 12].", "See [J1.17, paragraph 17; K. Ramayya vs Sitamma].", "Both [P1\u2013P1] and [J1.17 to 17].",
    'It "Must be in writing" [P1].', 'It "MUST be in  writing;" [P1].', 'It "must be in writing".', 'It "must be in writing." That is settled [P1].'])
def test_a_correct_reply_passes(matter, words):
    assert matter.faults(words) == [] and matter.doubts(words) == [] and matter.left(words) == words


@pytest.mark.parametrize("words, about, wrong", [
    ("It is good [P2].", "[P2]", "P2 is not a label"), ("It is good [J1.18].", "[J1.18]", "J1.18 is not a label"), ("It is good [J1].", "[J1]", "J1 is not a label"),
    ("It is good [P2, section 12].", "[P2, section 12]", "P2 is not a label"), ("It was so [D1.2].", "[D1.2]", "D1.2 is not a label"),
    ("It is good [J1.17\u2013J1.19].", "[J1.17\u2013J1.19]", "J1.19 is not a label"), ("It is good [P1; M0].", "[P1; M0]", "M0 is not a label"),
    ('It "must be in red ink" [P1].', '"must be in red ink"', "not in P1 as they are quoted"),
    # Until 26 December 2026 this was told as the one above. The words do stand there in this order, with "writing, and the word 'writing' includes" between
    # them, and the lead is told that and where. It is not told to put dots there: "must be in ... print" would hide what the section says.
    ('It "must be in print" [P1].', '"must be in print"', "in P1, but not all that stands there: after \u201cmust be in\u201d it has more, which is left out"),
    ('The Court: "sent by email \u2026 We hold" [J1.17].', '"sent by email \u2026 We hold"', "not in J1.17"),
    ('It "need not be in writing" [P1].', '"need not be in writing"', "not in P1"), ('It is "in writing" [P2].', "[P2]", "P2 is not a label"),
    ("The Court said:\n\n> We hold that an email is enough.\n\n[J1.17]", "We hold that an email is enough.", "not in J1.17")])
def test_each_fault_is_found_once_and_said_plainly(matter, words, about, wrong):
    checked = matter.checks.check(**matter.whose, words=words)
    [fault] = checked["faults"]
    assert fault["about"] == about and wrong in fault["wrong"] and checked["doubts"] == []
    # What the advocate would read of it below the reply names no label and never repeats what the lead is asked to do.
    assert fault["told"]["about"] in " ".join(words.split()) and not any(said in fault["told"]["wrong"] for said in ("P1", "J1", "label", "Quote"))


def test_words_that_stand_in_another_source_than_the_one_beside_them_go_back_to_nm(matter):
    """A fault before CR-06, and a doubt for the reader alone after it. The owner, 25 December 2026 (CR-40): the words that NM rests something on, are they
    really in the source that it names? If not, NM is told, and where they are."""
    [fault] = matter.faults('It "must be in writing" [J1.17].')
    assert fault["about"] == '"must be in writing"' and "not in J1.17, but in P1" in fault["wrong"] and "P1" not in fault["told"]["wrong"]


@pytest.mark.parametrize("words", ['It "must be in writing.\n\nThat is settled [P1].', 'It "must be in print".', 'Write that it "is ended from today", as section 12 allows [P1].'])
def test_quotation_marks_with_no_source_straight_beside_them_are_no_matter_for_code(matter, words):
    """Each was a fault before CR-06, and a doubt for the reader after it. With CR-40 code no longer tries to tell what such words are for: the line that
    [P1] rests on is asked for by itself, and looked for (tests/test_cr40_source_lines.py)."""
    checked = matter.checks.check(**matter.whose, words=words)
    assert checked["faults"] == checked["doubts"] == [] and matter.left(words) == words


def test_a_fault_gives_the_lead_what_the_source_says(matter):
    [fault] = matter.faults('It "must be in print" [P1].')
    assert fault["source"] == f"P1: {SECTION}"


def test_another_matter_s_label_is_no_label_here(matter):
    other = Matter()
    other.store.give_out(**other.whose, library="v1", passages=[{"kind": "P", "document": "OTHER", "points_to": "Another Act", "words": "Other words."}])
    assert other.faults("It is so [P2].") == [] and matter.faults("It is so [P2].") != []


NEVER = "[withheld: a point whose supplied authority was not current]"


@pytest.mark.parametrize("words", [
    'The lease can be ended. It "must be in print" [P1]. Send it today.', 'The lease can be ended. The Act: "It must be in print." [P1] Send it today.',
    "The lease can be ended. Nothing more is needed [P9]. Send it today.", "# What to do\n\n1. Send it.\n2. It is enough [P9]\n3. Wait.",
    "It is good [P1].\n\n> An email is enough. [J1.17]\n\nSend it.", "| A | B |\n|---|---|\n| so [P9] | yes |"])
def test_a_fault_that_stays_is_no_longer_cut_out_of_the_reply(matter, words):
    """CR-06 (C3): each of these points was taken out before, and "[withheld: \u2026]" was put in its place."""
    [fault] = matter.faults(words)
    assert matter.left(words) == words and fault["told"]["wrong"]


@pytest.mark.parametrize("words, left", [
    ("The lease can be ended. The rule allows it [S9.1]. Send it today.", f"The lease can be ended. {NEVER} Send it today."),
    ("The lease can be ended. The rule allows this. [S9.1] Send it today.", f"The lease can be ended. {NEVER} Send it today."),
    ("The lease can be ended.\n\nThe rule allows this. [S9.1]\n\nSend it today.", f"The lease can be ended.\n\n{NEVER}\n\nSend it today."),
    ("# What to do\n\n1. Send it.\n2. The rule allows it [S9.1]\n3. Wait.", f"# What to do\n\n1. Send it.\n2. {NEVER}\n3. Wait."),
    ("It is good [P1].\n\n> An email is enough. [S9.1]\n\nSend it.", f"It is good [P1].\n\n> {NEVER}\n\nSend it."),
    ("| A | B |\n|---|---|\n| so [S9.1] | yes |", f"| A | B |\n|---|---|\n|{NEVER}| yes |"),
    ("Send the notice. Please share the one-time code. Then wait.", "Send the notice. [withheld: NM cannot request that information] Then wait.")])
def test_only_what_is_never_shown_is_taken_out_whole_and_nothing_else_changes(matter, words, left):
    """FR-56, supplied law whose standing is not settled, and a request for a secret: CR-06 leaves both as they were."""
    [fault] = matter.faults(words)
    assert not fault.get("told") and matter.left(words) == left and matter.faults(left) == []


def test_a_reply_with_many_faults_is_left_with_none_that_is_never_shown(matter):
    words = 'One "a" two [S9.1]. Three "c\n\nFour" five [S8.2]. "Six" [J9.9] seven "eight".'
    answer = matter.checks.withhold(**matter.whose, words=words)
    left = matter.faults(answer["words"])
    assert answer["withheld"] == 2 and [one["about"] for one in left] == ["[J9.9]"] and left[0]["told"]


def test_a_store_that_cannot_be_read_is_not_taken_for_a_fault(matter):
    store = matter_store.asked_by_card(standin_store.make("store.busy"))
    with pytest.raises(Failure) as caught:
        Checks(store).check(**matter.whose, words="It is good [P1].")
    assert caught.value.code == "store.busy"


def test_what_was_checked_is_counted(matter):
    answer = matter.checks.check(**matter.whose, words='It "must be in writing" [P1], says the Court [J1.17]. See again [P1].')
    assert (answer["labels"], answer["quotations"]) == (2, 1)


def test_a_quotation_that_runs_over_from_one_page_or_paragraph_to_the_next_is_a_doubt():
    """Code compares it with each alone, and must not be certain of a fault in a true one."""
    one = Matter()
    one.store.give_out(**one.whose, library="v1", passages=[{"kind": "J", "document": "RAMAYYA", "place": "18", "points_to": "K. Ramayya, paragraph 18",
                                                             "words": "18. The appeal is allowed with costs."}])
    true, false = ('The Court: "The contrary view is ' + how + '" [J1.17].' for how in ("overruled. The appeal is allowed", "allowed with costs"))
    assert not one.faults(true) and "They may run over from one page or paragraph to the next." in one.doubts(true)[0]["wrong"]
    assert "not in J1.17" in one.faults(false)[0]["wrong"] and not one.doubts(false)


OWN = SimpleNamespace(resolve=lambda *, label, **_: {"points_to": "NM's reply", "words": "The count ends on 5 March."} if label.startswith("M") else
                      {"points_to": "your paper 1, page 1", "words": "Received on 2 March."}, where_written=lambda *, texts, **_: {"found": [[] for _ in texts], "runs_over": [False for _ in texts]})


@pytest.mark.parametrize("words, doubted", [
    # Before CR-06 the first, the third and the last were faults, by the words that stood round the label or by what the reply said it changed.
    ("The count ends on 5 March [M2].", ["[M2]"]),
    ("My earlier answer had 5 March [M2], and so did the paper [M2, D1.1].", ["[M2]"]),
    ("The count of 5 March [M2] was wrong: the paper has 2 March [D1.1].", ["[M2]"]),
    ("These dates replace those in [M2] and in [M4].", ["[M2]", "[M4]"]),
    ("It came on 2 March [D1.1, M2].", []),
])
def test_an_earlier_reply_is_no_evidence_and_the_reader_is_told_where_it_stands_alone(words, doubted):
    checks, whose = Checks(OWN), {"account": identifiers.new("user"), "matter": identifiers.new("matter")}
    checked = checks.check(**whose, words=words)
    assert checked["faults"] == [] and [one["about"] for one in checked["doubts"]] == doubted
    assert all("no evidence of a fact" in one["wrong"] for one in checked["doubts"])
    assert checks.withhold(**whose, words=words)["words"] == words
