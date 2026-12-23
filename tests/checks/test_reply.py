"""Each check catches its fault, and correct replies pass (docs/03_design/part-08-checks.md, section 7)."""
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
    "| Point | Source |\n|---|---|\n| It \"must be in writing\" [P1] | section 12 |"])
def test_a_correct_reply_passes(matter, words):
    assert matter.faults(words) == [] and matter.left(words) == words


@pytest.mark.parametrize("words, about, wrong", [
    ("It is good [P2].", "[P2]", "P2 is not a label"), ("It is good [J1.18].", "[J1.18]", "J1.18 is not a label"), ("It is good [J1].", "[J1]", "J1 is not a label"),
    ("It is good [P1, section 12].", "[P1, section 12]", "section 12 is not a label"), ("It was so [D1.2].", "[D1.2]", "D1.2 is not a label"),
    ('It "must be in print" [P1].', '"must be in print"', "not in P1 as they are quoted"), ('It "Must be in writing" [P1].', '"Must be in writing"', "not in P1"),
    ('It "must be in writing" [J1.17].', '"must be in writing"', "not in J1.17"),
    ('The Court: "sent by email \u2026 We hold" [J1.17].', '"sent by email \u2026 We hold"', "not in J1.17"),
    ('It "must be in writing".', '"must be in writing"', "no label after them"),
    ('It "must be in writing." That is settled [P1].', '"must be in writing."', "no label after them"),
    ('It "must be in writing.\n\nThat is settled [P1].', '"', "has no partner"),
    ("The Court said:\n\n> We hold that an email is enough.\n\n[J1.17]", "We hold that an email is enough.\n", "not in J1.17")])
def test_each_fault_is_found_once_and_said_plainly(matter, words, about, wrong):
    [fault] = matter.faults(words)
    assert fault["about"] == about and wrong in fault["wrong"]


def test_a_fault_gives_the_lead_what_the_source_says(matter):
    [fault] = matter.faults('It "must be in print" [P1].')
    assert fault["source"] == f"P1: {SECTION}"


def test_another_matter_s_label_is_no_label_here(matter):
    other = Matter()
    other.store.give_out(**other.whose, library="v1", passages=[{"kind": "P", "document": "OTHER", "points_to": "Another Act", "words": "Other words."}])
    assert other.faults("It is so [P2].") == [] and matter.faults("It is so [P2].") != []


@pytest.mark.parametrize("words, left", [
    ('The lease can be ended. It "must be in print" [P1]. Send it today.',
     "The lease can be ended. [withheld: words that NM did not find in their source, The Leases Act, 1901, section 12] Send it today."),
    ('The lease can be ended. The Act: "It must be in print." [P1] Send it today.',
     "The lease can be ended. [withheld: words that NM did not find in their source, The Leases Act, 1901, section 12] Send it today."),
    ("The lease can be ended. Nothing more is needed [P9]. Send it today.",
     "The lease can be ended. [withheld: a statement whose source NM could not confirm] Send it today."),
    ("The lease can be ended. Nothing more is needed. [P9] Send it today.",
     "The lease can be ended. [withheld: a statement whose source NM could not confirm] Send it today."),
    ("# What to do\n\n1. Send it.\n2. It is enough [P9]\n3. Wait.", "# What to do\n\n1. Send it.\n2. [withheld: a statement whose source NM could not confirm]\n3. Wait."),
    ("It is good [P1].\n\n> An email is enough. [J1.17]\n\nSend it.",
     "It is good [P1].\n\n> [withheld: words that NM did not find in their source, K. Ramayya vs Sitamma (Supreme Court of India, 1999), paragraph 17]\n\nSend it."),
    ("| A | B |\n|---|---|\n| so [P9] | yes |", "| A | B |\n|---|---|\n|[withheld: a statement whose source NM could not confirm]| yes |")])
def test_what_still_fails_is_taken_out_whole_and_nothing_else_changes(matter, words, left):
    assert matter.left(words) == left and matter.faults(left) == []


def test_a_reply_with_many_faults_is_left_with_none(matter):
    words = 'One "a" two "b" [P9]. Three "c\n\nFour" five [P1]. "Six" [J9.9] seven "eight".'
    answer = matter.checks.withhold(**matter.whose, words=words)
    assert answer["withheld"] >= 2 and matter.faults(answer["words"]) == []


def test_a_store_that_cannot_be_read_is_not_taken_for_a_fault(matter):
    store = matter_store.asked_by_card(standin_store.make("store.busy"))
    with pytest.raises(Failure) as caught:
        Checks(store).check(**matter.whose, words="It is good [P1].")
    assert caught.value.code == "store.busy"


def test_what_was_checked_is_counted(matter):
    answer = matter.checks.check(**matter.whose, words='It "must be in writing" [P1], says the Court [J1.17]. See again [P1].')
    assert (answer["labels"], answer["quotations"]) == (2, 1)


OWN = SimpleNamespace(resolve=lambda *, label, **_: {"points_to": "NM's reply", "words": "The count ends on 5 March."} if label.startswith("M") else
                      {"points_to": "your paper 1, page 1", "words": "Received on 2 March."})


@pytest.mark.parametrize("words, changed, stands", [
    ("The count ends on 5 March [M2].", [], False),
    ("The count ends on 5 March [M2].", ["M4"], False),
    ("My earlier answer had 5 March [M2].", [], True),
    ("NM's earlier reply had 5 March [M2].", [], True),
    ("The previous work [M2] had 5 March.", [], True),
    # CR-04: this reply says that it changes that one, so any words may name it.
    ("The count of 5 March [M2] was wrong: the paper has 2 March [D1.1].", ["M2"], True),
    ("These dates replace those in [M2] and in [M4].", ["M2"], False),
    ("These dates replace those in [M2] and in [M4].", ["M2", "M4"], True),
])
def test_an_earlier_reply_is_no_evidence_but_can_be_named_where_it_is_changed(words, changed, stands):
    checks, whose = Checks(OWN), {"account": identifiers.new("user"), "matter": identifiers.new("matter")}
    given = {"changed": changed} if changed else {}
    faults = checks.check(**whose, words=words, **given)["faults"]
    assert (not faults) is stands and all("not evidence of a fact" in one["wrong"] for one in faults)
    assert (checks.withhold(**whose, words=words, **given)["words"] == words) is stands
