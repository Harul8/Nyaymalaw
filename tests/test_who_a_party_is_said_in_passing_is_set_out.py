"""Plan AN.62 (D428): who a party is, where the originals say it only in passing - a title or capacity given with a name - is set out
as the account of whoever gives it, so that the party's description, which shows only facts (D372), can show it. One sentence of the
factual writer's instructions; no form, code, call or saved record changes. Offline: it proves the words the writer is given and where
they stand, not how the writer follows them, which only a paid check measures."""
from nm.core_engine import research

CHOOSE = ("In a party's role_facts choose only the fact or two that best tell the advocate who they are in this matter, and leave the "
          "rest to the facts.")
SAID = ("Where the originals say who a party is only in passing, a title or capacity given with their name, set it out as the account "
        "of whoever gives it, so that their description can show it.")


def test_the_writer_is_asked_to_set_out_who_a_party_is_where_it_is_said_only_in_passing():
    written = " ".join(research.INTAKE.split())
    assert written.count(SAID) == 1
    assert written.index(CHOOSE) + len(CHOOSE) + 1 == written.index(SAID), "it follows what a party's description chooses"


def test_the_forms_are_as_they_were():
    assert set(research.INTAKE_SCHEMA["properties"]["parties"]["items"]["properties"]) == {"who", "role_facts", "parts", "acts_for"}
    assert set(research.INTAKE_SCHEMA["properties"]["facts"]["items"]["properties"]) == {
        "id", "speaker", "reported_by", "told_to", "statement", "advocate_words", "certainty"}
