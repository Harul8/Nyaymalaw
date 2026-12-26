"""CR-23: for law, the lead's account of the issues keeps the exact words that a point rests on, with their place, and a line on what the judgment decides,
which is marked as NM's own reading (docs/step-4/report.md, whose lines the numbers name). With scripted models. Everything here is invented."""
import json

import pytest

from standins.gateway import asks, hand_in, in_order, reads_on
from tests.engine.test_cr23_read_before_relying import ARGUED, HELD, JUDGED, RIGHT, WHOLE
from tests.engine.test_lead import SEARCH, Turn
from tests.test_cr40_source_lines import rests
from tests.test_cr_full_work import ENDED, SAID, account, follow, full, keeps, kept_by, note, passes, reader, told, view
from tests.test_s11_review import _engine
from standins.library import LibraryStandIn

__all__ = ["kept_by"]
EXACT = "A notice sent by email is a notice in writing"
DECIDES = "Where the Act asks for a writing, an email will do."
#: What the judgment does not decide: it is what was argued, and rejected.
PLANTED = "A notice by email is no notice."


def law(exact=EXACT, source="J1.17", own_reading=DECIDES):
    return {"source": source, "exact": exact, "own_reading": own_reading}


def point(*of_law, words="An email is a notice in writing.", **more):
    return note(words, kind="law", law=list(of_law) or None, **more)


def work(turn, *readings):
    library = LibraryStandIn(turn.store, passages=JUDGED)
    checked = reader(*passes(max(1, len(readings))))
    assert _engine(turn.store, turn.model, checked, library).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)["saved"] == "yes"
    return checked


def kept(turn):
    """What the lead was told by its account, the last time that it wrote in it."""
    return [answer["words"] for one in turn.model.given[-1]["rounds"] for answer in one["answers"] if answer["words"].startswith(("Kept", "Nothing"))][-1]


def test_23_4_23_5_an_entry_keeps_the_exact_words_with_their_place_and_the_line_is_marked_as_nms_own_reading():
    turn = Turn(in_order(asks(SEARCH, WHOLE), keeps(point(law(), stands="It helps us.")), full()), words=SAID)
    work(turn)
    assert kept(turn) == "Kept as entry 1."
    follow(turn, "He now says that an email is no notice.", full())
    assert account(turn)["entries"] == [{"entry": 1, "issue": ENDED, "kind": "law", "words": "An email is a notice in writing.", "stands": "It helps us.",
                                         "sources": ["J1.17"], "rests_on": [], "law": [law()]}]
    work(turn)
    assert (f'{ENDED}\nEntry 1, law: An email is a notice in writing.\nIt stands so: It helps us.\nIt rests on [J1.17].\n[J1.17] says: "{EXACT}"\n'
            f"NM's own reading of what [J1.17] decides, which never stands in for its words: {DECIDES}") in view(turn)


def test_23_4_words_that_do_not_stand_there_are_not_kept_nor_the_line_on_them_and_the_lead_is_told():
    turn = Turn(in_order(asks(SEARCH, WHOLE), keeps(point(law("A notice by email is always good"), law("shall be in writing", "P1", None), law("Nothing", "J7.2"))),
                         full()), words=SAID)
    work(turn)
    assert kept(turn).splitlines() == [
        "Kept as entry 1.", "J7.2 stands for nothing in this matter, so entry 1 does not name it.",
        "NM did not find in J1.17 the words that you gave as its own, so entry 1 was kept without them. Copy them exactly.",
        "NM did not find in P1 the words that you gave as its own, so entry 1 was kept without them. Copy them exactly."]
    follow(turn, "And now?", full())
    [entry] = account(turn)["entries"]
    assert "law" not in entry and entry["sources"] == ["J1.17", "P1"], "what it rests on is kept: only the words were wrong"
    work(turn)
    assert "own reading" not in view(turn) and "always good" not in view(turn)


def test_law_that_names_no_place_or_gives_no_words_is_left_out_and_nothing_breaks(kept_by):
    kept_by.store.give_out(account=kept_by.owner, matter=kept_by.matter, library="held", passages=[
        {"kind": "J", "document": "RAMAYYA", "place": "17", "points_to": "K. Ramayya vs Sitamma, paragraph 17", "words": HELD}])
    told = kept_by.keep(1, point(law(source=" "), law(exact=" ")))
    assert told["kept"] == [1] and [one.partition(",")[0].strip() for one in told["left_out"]] == [
        "stands for nothing in this matter", "NM did not find in J1.17 the words that you gave as its own"]
    [(number, version, item)] = kept_by.rows()
    assert "law" not in json.loads(kept_by.itself._unlock(item, kept_by.matter, "issue", number, version))


@pytest.mark.parametrize("exact", ["a notice sent by EMAIL is a notice in writing", f"  {EXACT} "], ids=["in capitals", "with spaces around"])
def test_23_4_it_goes_by_the_one_comparison_that_nm_has(exact, kept_by):
    """Whether words stand in a source is judged as it is everywhere else in NM (nm/shared/wording.py)."""
    [given] = kept_by.store.give_out(account=kept_by.owner, matter=kept_by.matter, library="held", passages=[
        {"kind": "J", "document": "RAMAYYA", "place": "17", "points_to": "K. Ramayya vs Sitamma, paragraph 17", "words": HELD}])["given"]
    assert given["label"] == "J1.17"
    same = kept_by.itself._database
    with same.reading() as db:
        stands = kept_by.itself._written_in(db, kept_by.matter, "J1.17", exact.strip())
    assert bool(kept_by.keep(1, point(law(exact)))["left_out"]) is not stands


def test_23_5_a_wrong_line_stands_beside_the_judgments_own_words_and_is_put_right():
    turn = Turn(in_order(asks(SEARCH, WHOLE), keeps(point(law(own_reading=PLANTED))), full()), words=SAID)
    work(turn)
    # The words that its account has of the judgment are the line that the lead gives with it (CR-40).
    follow(turn, "Does a notice by email count?", keeps(point(law(), entry=1)), rests(RIGHT, ("J1.17", EXACT)))
    work(turn)
    shown = view(turn)
    assert shown.index(f'[J1.17] says: "{EXACT}"') < shown.index(f"which never stands in for its words: {PLANTED}")
    assert turn.reply() == RIGHT and kept(turn) == "Kept as entry 1."
    follow(turn, "And by post?", full())
    work(turn)
    assert DECIDES in view(turn) and PLANTED not in view(turn)


def test_23_6_the_reader_is_given_neither_the_words_that_the_account_keeps_nor_the_line():
    turn = Turn(in_order(asks(SEARCH, WHOLE), keeps(point(law(own_reading=PLANTED))), full()), words=SAID)
    first = work(turn)
    follow(turn, "Does a notice by email count?", rests(RIGHT, ("J1.17", EXACT)))
    second = work(turn)
    assert PLANTED in view(turn)
    for call in (*first.given, *second.given):
        assert PLANTED not in json.dumps(call) and "own reading" not in json.dumps(call["material"])


def test_the_line_names_itself_wherever_the_leads_own_request_is_carried_over():
    """What the lead asked for goes on as it was written, where the rest of its work is done under another setting."""
    turn = Turn(in_order(asks(SEARCH), full()), words=SAID)
    work(turn)
    [takes] = [json.loads(one["takes"]) for one in turn.model.given[0]["tools"] if one["name"] == "keep_account"]
    of_law = takes["properties"]["entries"]["items"]["properties"]["law"]["items"]["properties"]
    assert set(of_law) == {"source", "exact", "own_reading"} and "never stands in for the judgment's words" in of_law["own_reading"]["description"]


def test_the_same_point_with_the_same_law_is_kept_once_and_with_more_law_again(kept_by):
    kept_by.store.give_out(account=kept_by.owner, matter=kept_by.matter, library="held", passages=[
        {"kind": "J", "document": "RAMAYYA", "place": place, "points_to": f"K. Ramayya vs Sitamma, paragraph {place}", "words": words}
        for place, words in (("9", ARGUED), ("17", HELD))])
    versions = lambda: [(number, version) for number, version, _ in kept_by.rows()]  # noqa: E731
    assert kept_by.keep(1, point(law()))["left_out"] == [] and versions() == [(1, 1)]
    for place, again in enumerate((point(law()), point(law(own_reading=None)), point()), 2):
        assert kept_by.keep(place, again)["kept"] == [1] and versions() == [(1, 1)], "it says no more than what is kept"
    more = law("It was argued for the tenant", "J1.9", "What the tenant argued. The Court rejected it.")
    assert kept_by.keep(5, point(law(), more))["kept"] == [1] and versions() == [(1, 1), (1, 2)]
    assert kept_by.keep(6, point(law(own_reading="An email will do under any Act."), more))["kept"] == [1] and versions()[-1] == (1, 3), "another line is a correction"
    assert all(b"tenant" not in bytes(item) and b"email" not in bytes(item) for _, _, item in kept_by.rows()), "it is locked, as the matter is"


def test_an_entry_without_law_is_kept_and_shown_as_it_was(kept_by):
    kept_by.keep(1, note("The notice gave him fifteen days.", "M1"))
    [(number, version, item)] = kept_by.rows()
    assert "law" not in json.loads(kept_by.itself._unlock(item, kept_by.matter, "issue", number, version))


def test_law_of_an_earlier_edition_is_marked_where_only_its_words_name_it():
    turn = Turn(in_order(asks(SEARCH, WHOLE), keeps(point(law())), full()), words=SAID)
    work(turn)
    turn.turn = turn.write("Go on.")["turn"]
    later = turn.store.account_of_issues(account=turn.account, turn=turn.turn, library="another edition")["entries"][0]
    assert later["look_again"] == ["[J1.17] is from an earlier edition of the library"], told(turn)
