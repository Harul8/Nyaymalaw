"""A last day is counted from its date however people write it (DR-045: "however it is written"), the year left out included.

Real runs of 23 December 2026: advocates write "It reached my client on 10 December". The count refused it, so the lead was sent back three
times and the board lost its last day, and in the end every other change of that reply too."""
import pytest

from nm.shared.projection import days_as_kept, last_days_counted


def counted(start, day, period="fifteen days"):
    """The day and its working where code's own count comes to it, and None where it does not or cannot."""
    [one] = last_days_counted([{"day": day, "start": {"text": start, "source": "M1"}, "period": {"text": period, "source": "M2"}, "purpose": "Reply"}])
    return None if one.gives or one.doubt else [(day, one.working)]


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


@pytest.mark.parametrize("start,day,period,first", [
    ("Please see this. My client got it on the 17th.", "2026-12-27", "ten days", "17 December 2026"),
    ("received on 17th inst.", "2026-12-27", "ten days", "17 December 2026"),
    ("the 28th", "2027-01-12", "fifteen days", "28 December 2026"),
    ("on the 30th", "2027-02-28", "one month", "30 January 2027"),
    ("signed on the 4th", "2027-05-04", "three years", "4 May 2024"),
])
def test_a_day_alone_counts_in_the_month_that_gives_the_day_and_the_board_says_so(start, day, period, first):
    """Live run of 23 December 2026: "My client got it on the 17th", said in the same month. The lead read it rightly in its context. The
    count had those words alone, refused the right last day, and NM then asked the advocate again and again which month was meant."""
    assert counted(start, day, period) == [(day, f"{period[:1].upper()}{period[1:]} counted from {first} (its month and year are not written "
                                                 "there), that day itself left out")]


@pytest.mark.parametrize("start,day,period,first", [
    ("She got it yesterday.", "2027-01-01", "ten days", "22 December 2026"),
    ("it may have come last Thursday", "2026-12-27", "ten days", "17 December 2026"),
    ("the day after their letter", "2027-01-13", "one month", "13 December 2026"),
    ("at the end of last month", "2027-02-28", "one month", "31 January 2027"),
    ("ఆమెకు నిన్న అందింది", "2027-01-01", "ten days", "22 December 2026"),
])
def test_words_with_no_date_in_them_count_from_the_day_nm_reads_them_to_mean_and_the_board_says_so(start, day, period, first):
    """The owner, 23 December 2026: such words are to be read in the overall context. That is for the lead and for the independent reader,
    who have all of it. Code has the few words alone, and does not overrule them for what it cannot read."""
    assert counted(start, day, period) == [(day, f"{period[:1].upper()}{period[1:]} counted from {first} (the date itself is not written "
                                                 "there, and this is how NM reads those words), that day itself left out")]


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
    ("on the 11th", "2026-12-25"),                                    # not what the count comes to in any month
    ("between the 10th and the 12th", "2026-12-25"),                  # two days
    ("in November or on the 10th", "2026-12-25"),                     # a month beside it, which may be its own
    ("It came in May", "2026-06-14"),
    ("sent on 1/12/2026 and 2/12/2026, received on the 10th", "2026-12-25"),
    ("10 December", "2026-02-30"),                                    # no such last day
])
def test_what_does_not_give_that_one_date_is_still_refused(start, day):
    assert counted(start, day) is None
