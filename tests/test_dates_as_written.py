"""A last day is counted from its date however people write it (DR-045: "however it is written"), the year left out included.

Real runs of 23 December 2026: advocates write "It reached my client on 10 December". The count refused it, so the lead was sent back three
times and the board lost its last day, and in the end every other change of that reply too."""
import pytest

from nm.shared.projection import days_as_kept, last_days_counted


def counted(start, day, period="fifteen days"):
    given = {"day": day, "start": {"text": start, "source": "M1"}, "period": {"text": period, "source": "M2"}, "purpose": "Reply"}
    return last_days_counted([given], lambda label, text: True)


@pytest.mark.parametrize("start,day,period,first", [
    ("It reached my client on 10 December.", "2026-12-25", "fifteen days", "10 December 2026"),
    ("We got it on the 3rd of March", "2027-04-02", "30 days", "3 March 2027"),
    ("March 3rd", "2027-04-02", "30 days", "3 March 2027"),
    ("delivered on 28 Dec.", "2027-01-12", "fifteen days", "28 December 2026"),
    ("signed on 4 May", "2027-05-04", "three years", "4 May 2024"),
])
def test_a_date_without_its_year_counts_in_the_year_that_gives_the_day_and_the_board_says_so(start, day, period, first):
    assert counted(start, day, period) == [(day, f"{period[:1].upper()}{period[1:]} counted from {first} (its year is not written there), "
                                                 "that day itself left out")]


@pytest.mark.parametrize("start", ["Date of delivery: 10 / 12 / 2026", "10 - 12 - 2026", "10-DEC-2026", "10/Dec/26", "10 December '26", "10th day of December, 2026",
                                   "10 December 2026", "10/12/2026", "10.12.26", "10-12-26", "December 10, 2026", "2026-12-10"])
def test_a_date_with_its_year_counts_as_before(start):
    assert counted(start, "2026-12-25") == [("2026-12-25", "Fifteen days counted from 10 December 2026, that day itself left out")]


def test_only_a_last_days_own_day_is_put_in_the_kept_form_and_only_where_it_is_one_full_date():
    period = {"text": "fifteen days from 1 December 2026", "source": "M2"}
    given = {"last_days": [{"day": "25 December 2026", "period": period}, {"day": "25 December", "period": period}, {"day": None, "period": period}],
             "issues": [{"last_days": [{"day": "25/12/26", "period": period}]}], "reply": "25 December 2026", "other": {"day": "25 December 2026"}}
    kept = days_as_kept(given)
    assert [one["day"] for one in kept["last_days"]] == ["2026-12-25", "25 December", None] and kept["issues"][0]["last_days"][0]["day"] == "2026-12-25"
    assert (kept["reply"], kept["other"], kept["last_days"][0]["period"]) == (given["reply"], given["other"], period)
    assert days_as_kept("text") == "text" and days_as_kept(None) is None


@pytest.mark.parametrize("start,day", [
    ("It reached my client on 10 December.", "2026-12-26"),           # not what the count comes to in any year
    ("between 10 December and 12 December", "2026-12-25"),            # two dates
    ("some time in December", "2026-12-25"),                          # no day
    ("on 31 November", "2026-12-16"),                                 # no such day
    ("10 December 2025", "2026-12-25"),                               # the year is written, and it is another one
    ("10/12/25", "2026-12-25"),
])
def test_what_does_not_give_that_one_date_is_still_refused(start, day):
    assert counted(start, day) is None
