"""An Act or a judgment opens by its name, by a short name in common use, or by any citation the library holds (CR-21, FR-12). What fits only one
opens with its full title; what fits several is listed; and what does not fit is said, and never opened as if it were the one asked for.

Here the library is asked as NM's lead asks it, on files. How names are matched is tested in `test_case_names.py`, `test_act_names.py` and
`test_citations.py`."""
import hashlib
import json

import pytest

from nm.authority_sources import stores
from nm.shared.failures import Failure
from tests.authority_sources import named_library
from tests.authority_sources.named_library import title
from tests.authority_sources.small_library import HC, SC, Reader

KAVERI = "M/S Kaveri Rubber Industries Private ... vs Anil Chand Mitra"
IPC_420 = "The Indian Penal Code, 1860, section 420"


@pytest.fixture(scope="module")
def place(tmp_path_factory):
    folder = tmp_path_factory.mktemp("named")
    named_library.make(folder)
    return folder


@pytest.fixture(scope="module")
def reader(place):
    return Reader(place)


def names(answer):
    return [one["points_to"] for one in answer["passages"]]


def opened(answer):
    """The full title of what was opened, or None."""
    return names(answer)[0].rpartition(", ")[0] if answer["passages"] else None


def refusal(call, **given):
    with pytest.raises(Failure) as caught:
        call(**given)
    return caught.value


# ------------------------------------------------------------------------------------------------- the test that was agreed (CR-21) ---

@pytest.mark.parametrize("asked, held", [
    ("Kaveri Rubber Industries", KAVERI),                                                        # by one party's name
    ("Kaveri Ruber Industries v. Anil Chand Mitra", KAVERI),                                     # with a small misspelling
    ("(2023) 5 SCC 100", KAVERI),                                                                # by its citation
    ("Kaveri Rubber Industries Pvt. Ltd. v. Anil Chand Mitra, (2023) 5 SCC 100", KAVERI)])       # as NM's own AI asks for it
def test_a_held_judgment_opens_with_its_full_title(reader, asked, held):
    assert opened(reader.read(judgment=asked)) == title(held)


@pytest.mark.parametrize("asked", [{"act": "IPC", "provision": "section 420"}, {"provision": "section 420 IPC"}, {"act": "section 420 IPC"}])
def test_section_420_ipc_opens(reader, asked):
    assert names(reader.read(**asked)) == [IPC_420]


def test_a_name_that_fits_three_lists_the_three_and_opens_none(reader):
    answer = reader.read(judgment="Mallesham v. State of A.P.")
    assert answer["passages"] == [] and sorted(answer["near"]) == sorted(title(one[0]) for one in named_library.JUDGED if "Mallesham" in one[0])


def test_a_judgment_that_is_not_held_is_never_passed_off_as_one_that_is(reader):
    answer = reader.read(judgment="Rajesh Kumar Tandon v. Sunanda Tandon")
    assert answer["passages"] == [] and answer["near"] == [title("Rakesh Kumar Tandon vs Sunanda Tandon")]
    assert "Rajesh" in " ".join(answer["about"])


# ----------------------------------------------------------------------------------------------- what the lead is told of what opened ---

def test_what_was_offered_opens_by_the_title_it_was_offered_under(reader):
    for asked in ({"judgment": "Mallesham"}, {"judgment": "Rajesh Kumar Tandon v. Sunanda Tandon"}):
        near = reader.read(**asked)["near"]
        assert near and [opened(reader.read(judgment=one)) for one in near] == near
    near = reader.read(act="Companies Act", provision="241")["near"]
    assert near == ["The Companies Act, 1956", "The Companies Act, 2013"]
    assert names(reader.read(act=near[1], provision="241")) == ["The Companies Act, 2013, section 241"]


def test_it_is_said_how_what_opened_differs_from_what_was_given(reader):
    judgment, plain = (reader.read(judgment=f"Nirmala Devi Chaturvedi v. Bhaskar {word} Works")["about"] for word in ("Cement", "Cemant"))
    assert judgment == [*plain, 'The library writes "Cemant" where "Cement" was given.'] and plain[0] == "The judgment has 2 numbered paragraphs."
    act = reader.read(act="Indian Penel Code", provision="420")
    assert names(act) == [IPC_420] and act["about"][-1] == '"Penel" was read as "Penal".'
    assert reader.read(act="Indian Penel Code", provision="421")["about"] == [
        "The library holds The Indian Penal Code, 1860, and no provision of exactly that number in it.", '"Penel" was read as "Penal".']


@pytest.mark.parametrize("asked, held", [("Kaveri Rubber Industries", KAVERI), ("Rakesh Kumar Tandon", "Rakesh Kumar Tandon vs Sunanda Tandon")])
def test_a_paragraph_that_is_not_there_is_refused_by_the_judgments_title(reader, asked, held):
    refused = refusal(reader.read, judgment=asked, paragraph="40")
    assert (refused.field, refused.problem, refused.remedy) == ("paragraph", f"{title(held)} has no paragraph of that number", "It runs from 1 to 2.")


def test_a_judgment_of_another_year_than_was_given_is_only_offered(reader):
    answer = reader.read(judgment="Kaveri Rubber Industries v. Anil Chand Mitra, 2019")
    assert (answer["passages"], answer["near"]) == ([], [title(KAVERI)]) and answer["about"][-1] == f"{title(KAVERI)}: it is of 2023, not 2019."


# ------------------------------------------------------------------------------------------------------------ an Act and its provision ---

@pytest.mark.parametrize("asked", [
    {"act": "Indian Penal Code", "provision": "section 420 IPC"}, {"act": "section 420 IPC", "provision": "S. 420"}, {"act": "IPC", "provision": "420 of the said Act"},
    {"act": IPC_420}, {"provision": IPC_420}, {"act": "Penal Code (IPC)", "provision": "420"}])
def test_the_act_and_its_provision_are_read_from_either_field(reader, asked):
    assert names(reader.read(**asked)) == [IPC_420]


def test_an_act_that_is_named_in_two_ways_reads_nothing(reader):
    answer = reader.read(act="CrPC", provision="section 420 IPC")
    assert answer["passages"] == [] and set(answer["near"]) == {"The Code of Criminal Procedure, 1973", "The Indian Penal Code, 1860"}
    assert answer["about"] == ['"CrPC" and "IPC" are not the same Act, so none was opened.']


def test_two_provisions_in_one_request_are_refused(reader):
    refused = refusal(reader.read, act="section 498A IPC", provision="section 420")
    assert (refused.field, refused.remedy) == ("provision", "Ask for each provision with its own request.")


@pytest.mark.parametrize("provision", ["section 420", "Order 39, Rule 1", "420", ""])
def test_a_provision_with_no_act_is_still_refused(reader, provision):
    assert refusal(reader.read, provision=provision).field == "label"


def test_a_title_that_ends_with_a_stop_is_shown_without_it(reader):
    assert names(reader.read(act="Telangana Forest Act", provision="20")) == ["Telangana Forest Act, 1967, section 20"]
    assert reader.read(act="Forest Act, 1963", provision="20")["near"] == ["Telangana Forest Act, 1967"]


# ------------------------------------------------------------------------------------------------------------ a search kept to one Act ---

def test_a_search_is_kept_to_an_act_by_its_short_name_and_says_which(reader):
    found = reader.search("made up for a test", kind="Acts", act="I.P.C.")
    assert {one["points_to"].rpartition(", ")[0] for one in found["acts"]} == {"The Indian Penal Code, 1860"}
    assert found["about"][0] == "Only The Indian Penal Code, 1860 was searched among the Acts."
    assert not any("was searched" in one for one in reader.search("made up", kind="Acts", act="The Indian Penal Code, 1860")["about"])
    assert found["about"][1:] == reader.search("made up for a test", kind="Acts", act="The Indian Penal Code, 1860")["about"]
    refused = refusal(reader.search, looking_for="made up", kind="Acts", act="Companies Act")
    assert (refused.field, refused.remedy) == ("act", "Search without it, or with one of these: The Companies Act, 1956; The Companies Act, 2013.")
    assert refusal(reader.search, looking_for="made up", kind="Acts", act="Motor Vehicles Act").remedy == "Search without it."


# ------------------------------------------------------------------------------------------------------------------- nothing else changes ---

def test_every_passage_opens_again_by_what_nm_called_it(reader):
    """The lead asks again for what an earlier answer named: "..., paragraph 2"."""
    for one in named_library.JUDGED:
        for paragraph in ("1", "2"):
            first = reader.read(judgment=title(one[0]), paragraph=paragraph)["passages"]
            again = reader.read(judgment=first[0]["points_to"])["passages"]
            assert (again[0]["label"], again[0]["points_to"]) == (first[0]["label"], f"{title(one[0])}, paragraph {paragraph}")
    for act, provisions in named_library.PROVISIONS.items():
        for provision in provisions:
            first = reader.read(act=named_library.ACTS[act], provision=provision)["passages"]
            assert reader.read(act=first[0]["points_to"])["passages"][0]["label"] == first[0]["label"]


@pytest.mark.parametrize("at", ["opening.1", "opening.12", "1", "12A", "12.3", "passage.7"])
def test_a_place_in_a_judgment_is_read_back_from_what_nm_calls_it(at):
    called = f"{title(KAVERI)}, {stores._for_a_reader(at)}"
    for said in (called, f"{called}.", called.upper(), called.replace(" vs ", "\nvs ")):
        name, place = stores.place_named(said)
        assert (" ".join(name.split()).casefold(), place.replace(" ", ".").rstrip(".").casefold()) == (title(KAVERI).casefold(), at.casefold())
    assert stores.place_named(title(KAVERI)) == (title(KAVERI), None)


def test_a_name_is_never_looked_for_by_meaning_and_the_library_is_not_written_to(place):
    class NoModel:
        def of(self, _):
            raise AssertionError("a name was sent to the model of meanings")
    before = {path: (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns) for path in place.rglob("*") if path.is_file()}
    asked = Reader(place, NoModel())
    asked.read(judgment="Kaveri Ruber Industries")
    asked.read(judgment="Pentakota v. Zillapalli")
    asked.read(act="Copmanies Act, 2013", provision="241")
    asked.read(act="XYZ Act", provision="1")
    assert {path: (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns) for path in place.rglob("*") if path.is_file()} == before


def test_what_a_look_up_needs_is_made_once_when_the_library_opens(place, monkeypatch):
    made, real = [], stores.Names
    monkeypatch.setattr(stores, "Names", lambda held: made.append(1) or real(held))
    asked = Reader(place)
    asked.library.verify_now()
    assert len(made) == 1, "ready before the first question"
    for name in ("Kaveri Rubber Industries", "(2023) 5 SCC 100", "Pentakota v. Zillapalli", "Mallesham"):
        asked.read(judgment=name)
    refusal(asked.read, judgment="Kaveri Rubber Industries", paragraph="40")
    assert len(made) == 1


def test_judgments_that_are_not_in_the_order_of_their_list_are_not_used(tmp_path):
    """A name would open the judgment after it."""
    def turned_round(_, folder):
        listed = json.loads((folder / "judgments.json").read_text(encoding="utf-8"))
        (folder / "judgments.json").write_text(json.dumps(listed[::-1]), encoding="utf-8")
    named_library.make(tmp_path, spoil=turned_round)
    assert refusal(Reader(tmp_path).read, judgment="Kaveri Rubber Industries").code == "library.unavailable"


def test_a_judgment_that_lacks_its_name_or_its_citations_keeps_no_other_from_opening(tmp_path):
    def lacking(db, _):
        db.execute("update chunks set blob = json_remove(blob, '$.case_name') where case_id like 'CASE_00001%'")
        db.execute("update chunks set blob = json_set(blob, '$.own_citations', null) where case_id like 'CASE_00002%'")
    named_library.make(tmp_path, [(KAVERI, SC, 2023, []), ("Zenora Mills vs Velgonda", HC, 1999, []), ("Tarakonda vs Velgonda", HC, 1998, [])], spoil=lacking)
    assert opened(Reader(tmp_path).read(judgment="Kaveri Rubber Industries")) == f"{KAVERI} ({SC}, 2023)"
