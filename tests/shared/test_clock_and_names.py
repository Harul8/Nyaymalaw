"""The clock, identifiers, labels and version stamps (docs/03_design/shared.md, sections 1 to 4)."""
from datetime import date, datetime, timedelta, timezone

import pytest

from nm.shared import clock, identifiers, labels, stamps
from nm.shared.failures import Failure


def test_the_day_is_india_s_day_whatever_zone_the_moment_came_in():
    """The earlier engine took a computer's own clock. At 6:31 in the evening UTC it is already tomorrow in India."""
    with clock.set_to(datetime(2026, 3, 31, 18, 31, tzinfo=timezone.utc)):
        assert clock.today() == date(2026, 4, 1)
    with clock.set_to(datetime(2026, 3, 31, 18, 29, tzinfo=timezone.utc)):
        assert clock.today() == date(2026, 3, 31)


def test_the_real_clock_agrees_with_utc():
    assert abs(clock.now() - datetime.now(timezone.utc)) < timedelta(seconds=2)
    assert clock.now().utcoffset() == timedelta(hours=5, minutes=30)


def test_a_saved_moment_carries_its_offset_and_reads_back_the_same():
    with clock.set_to(datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)):
        saved = clock.written(clock.now())
    assert saved == "2026-12-16T17:30:00.000000+05:30"
    assert clock.read(saved) == datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("wrong", [lambda: clock.written(datetime(2026, 1, 1)), lambda: clock.read("2026-01-01T10:00:00")])
def test_a_moment_without_its_offset_is_refused(wrong):
    with pytest.raises(ValueError):
        wrong()


def test_the_clock_goes_back_to_the_real_time_after_a_test():
    with clock.set_to(datetime(2001, 1, 1, tzinfo=timezone.utc)):
        pass
    assert clock.today().year > 2001


def test_identifiers_are_never_the_same_and_say_what_they_name():
    made = {identifiers.new("turn") for _ in range(10_000)}
    assert len(made) == 10_000
    assert all(identifiers.is_identifier(one, "turn") and not identifiers.is_identifier(one, "matter") for one in made)


@pytest.mark.parametrize("text", ["turn-7f3k9q", "Turn-" + "2" * 16, "turn_" + "2" * 16, "turn-" + "l" * 16, "D3.12", "", None, 7])
def test_what_is_not_an_identifier(text):
    assert not identifiers.is_identifier(text, "turn")


def test_an_identifier_never_looks_like_a_label():
    assert all(labels.read(identifiers.new(word)) is None for word in identifiers.WORDS)


def test_a_step_has_the_same_name_whenever_it_runs():
    turn = identifiers.new("turn")
    name = identifiers.step_name(turn, "research", "X2", 1)
    assert name == f"{turn}/research/X2/1" == identifiers.step_name(turn, "research", "X2", 1)
    assert identifiers.is_step_name(name)


@pytest.mark.parametrize("belongs_to, stage, on", [("matter-" + "2" * 16, "research", []), ("turn-" + "2" * 16, "Research", []),
                                                  ("turn-" + "2" * 16, "research", ["the sale deed"])])
def test_a_step_s_name_never_holds_words_of_a_matter(belongs_to, stage, on):
    with pytest.raises(ValueError):
        identifiers.step_name(belongs_to, stage, *on)


@pytest.mark.parametrize("text", ["D3.12", "M14", "P5", "J4.17", "J4.17A", "J2.17.2", "S2.4", "X2", "W3", "C2"])
def test_every_kind_of_label_is_read_and_written_back(text):
    assert str(labels.read(text)) == text


@pytest.mark.parametrize("text", ["D3", "M14.2", "D3.a", "D0.1", "D03.1", "Z4", "d3.12", "[D3.12]", "D3.12 ", "J4.", "", None, 3])
def test_what_is_not_a_label(text):
    assert labels.read(text) is None


def test_saved_work_is_converted_only_where_a_conversion_is_written():
    stamp = stamps.Stamp(format=1, library="acts_v5").saved()
    assert stamp["code"] and stamp["library"] == "acts_v5" and "model" not in stamp
    assert stamps.read_back("work", stamp, 1) == "work"
    assert stamps.read_back("work", stamp, 3, {1: str.upper, 2: lambda work: work + "!"}) == "WORK!"
    for wanted, conversions in ((2, {}), (3, {1: str.upper}), (0, {})):
        with pytest.raises(Failure) as refused:
            stamps.read_back("work", stamp, wanted, conversions)
        assert refused.value.code == "store.version_mismatch"
