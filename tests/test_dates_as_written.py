"""A last day is counted from its date however people write it (DR-045: "however it is written"), the year left out included.

Real runs of 23 December 2026: advocates write "It reached my client on 10 December". The count refused it, so the lead was sent back three
times and the board lost its last day, and in the end every other change of that reply too.

Until 25 December 2026 code read these words itself, with one pattern for each way of writing a date, and said beside the day what they left
out. The owner's word of that day governs now (CR-40): the lead, which has the whole matter in view, says which date and what length of time
the words mean, and code looks whether the words are really in their source, reads nothing out of them, and counts with what was given. The
cases are the same ones, and people can still compare: the board shows the words and the calculation side by side."""
import pytest

from nm.shared.projection import days_as_kept, last_days_counted


def counted(start, date, day, period=("fifteen days", 15, "day")):
    """Code's own count of one last day."""
    text, number, unit = period
    return last_days_counted([{"day": day, "start": {"text": start, "source": "M1", "date": date},
                               "period": {"text": text, "source": "M2", "number": number, "unit": unit}, "purpose": "Reply"}])[0]


FIFTEEN, TEN, THIRTY = ("fifteen days", 15, "day"), ("ten days", 10, "day"), ("30 days", 30, "day")
MONTH, YEARS = ("one month", 1, "month"), ("three years", 3, "year")


@pytest.mark.parametrize("start, date, day, period, calculation", [
    # The year left out.
    ("It reached my client on 10 December.", "2026-12-10", "2026-12-25", FIFTEEN, "10 December 2026 + 15 days"),
    ("We got it on the 3rd of March", "2027-03-03", "2027-04-02", THIRTY, "3 March 2027 + 30 days"),
    ("March 3rd", "2027-03-03", "2027-04-02", THIRTY, "3 March 2027 + 30 days"),
    ("delivered on 28 Dec.", "2026-12-28", "2027-01-12", FIFTEEN, "28 December 2026 + 15 days"),
    ("signed on 4 May", "2024-05-04", "2027-05-04", YEARS, "4 May 2024 + 3 years"),
    # The month left out too. Live run of 23 December 2026: "My client got it on the 17th", said in the same month. The lead read it rightly in
    # its context. The count had those words alone, refused the right last day, and NM then asked the advocate again and again which month was meant.
    ("Please see this. My client got it on the 17th.", "2026-12-17", "2026-12-27", TEN, "17 December 2026 + 10 days"),
    ("received on 17th inst.", "2026-12-17", "2026-12-27", TEN, "17 December 2026 + 10 days"),
    ("on the 30th", "2027-01-30", "2027-02-28", MONTH, "30 January 2027 + 1 month"),
    # No date in them at all. The owner, 23 December 2026: such words are to be read in the overall context.
    ("She got it yesterday.", "2026-12-22", "2027-01-01", TEN, "22 December 2026 + 10 days"),
    ("it may have come last Thursday", "2026-12-17", "2026-12-27", TEN, "17 December 2026 + 10 days"),
    ("at the end of last month", "2027-01-31", "2027-02-28", MONTH, "31 January 2027 + 1 month"),
    ("\u0c06\u0c2e\u0c46\u0c15\u0c41 \u0c28\u0c3f\u0c28\u0c4d\u0c28 \u0c05\u0c02\u0c26\u0c3f\u0c02\u0c26\u0c3f", "2026-12-22", "2027-01-01", TEN, "22 December 2026 + 10 days"),
    # A length of time in words that code never had on a list.
    ("10 December 2026", "2026-12-10", "2026-12-24", ("within a fortnight of receiving it", 14, "day"), "10 December 2026 + 14 days"),
    ("10 December 2026", "2026-12-10", "2026-12-25", ("\u0c2a\u0c26\u0c3f\u0c39\u0c47\u0c28\u0c41 \u0c30\u0c4b\u0c1c\u0c41\u0c32\u0c4d\u0c32\u0c4b", 15, "day"), "10 December 2026 + 15 days"),
    ("10 December 2026", "2026-12-10", "2026-12-31", ("three weeks", 3, "week"), "10 December 2026 + 3 weeks"),
])
def test_a_last_day_is_counted_from_what_nm_takes_the_words_to_mean_and_shows_both(start, date, day, period, calculation):
    count, words = counted(start, date, day, period), period[0]
    begun = start if start == calculation.split(" +")[0] else f"\u201c{start}\u201d"
    assert (count.gives, count.doubt) == (None, None)
    assert count.working == f"{words[:1].upper()}{words[1:]} counted from {begun}, that day itself left out ({calculation})"


@pytest.mark.parametrize("start", ["Date of delivery: 10 / 12 / 2026", "10 - 12 - 2026", "10-DEC-2026", "10/Dec/26", "10 December '26", "10th day of December, 2026",
                                   "10 December 2026", "10/12/2026", "10.12.26", "10-12-26", "December 10, 2026", "2026-12-10"])
def test_a_date_with_its_year_counts_as_before(start):
    count = counted(start, "2026-12-10", "2026-12-25")
    said = start if start == "10 December 2026" else f"\u201c{start}\u201d"
    assert (count.gives, count.doubt, count.working) == (None, None, f"Fifteen days counted from {said}, that day itself left out (10 December 2026 + 15 days)")


@pytest.mark.parametrize("start, date, day, gives", [
    ("It reached my client on 10 December.", "2026-12-10", "2026-12-26", "2026-12-25"),    # a day too late
    ("10 December 2025", "2025-12-10", "2026-12-25", "2025-12-25"),                         # the year is written, and it is another one
    ("on the 11th", "2026-12-11", "2026-12-25", "2026-12-26"),
    ("It came in May", "2026-05-15", "2026-06-14", "2026-05-30"),
])
def test_a_last_day_that_does_not_follow_from_the_date_given_is_told_and_what_the_count_gives(start, date, day, gives):
    count = counted(start, date, day)
    assert count.gives.isoformat() == gives and count.doubt is None


@pytest.mark.parametrize("missing, why", [
    ({"day": "2026-02-30"}, "no such day exists"),
    ({"start": {"text": "10 December 2026", "source": "M1"}}, "did not say which date"),
    ({"period": {"text": "fifteen days", "source": "M2"}}, "did not say how many days"),
    ({"period": {"text": "for ever", "source": "M2", "number": 9000, "unit": "year"}}, "longer than the calendar"),
    ({"start": None}, "neither a date to count from nor an earlier last day"),
])
def test_a_last_day_that_cannot_be_counted_is_shown_with_its_words_and_a_doubt(missing, why):
    """The second and third are matters from before CR-40: their last days stay on the board as they were given, and code does not read them again."""
    one = {"day": "2026-12-25", "start": {"text": "10 December 2026", "source": "M1", "date": "2026-12-10"},
           "period": {"text": "fifteen days", "source": "M2", "number": 15, "unit": "day"}, "purpose": "Reply"} | missing
    [count] = last_days_counted([one])
    assert why in count.doubt and count.gives is None and count.working.startswith(f"Worked out from \u201c{one['period']['text']}\u201d")


def test_what_a_last_day_gives_over_and_above_is_left_out_and_its_own_day_is_not_touched():
    """Before CR-40 a day written "25 December 2026" was put in the kept form by code. Now its field says how to write it, and any other way is
    sent back (tests/test_cr40_source_lines.py)."""
    both = {"day": "25 December 2026", "period": {"text": "fifteen days"}, "start": {"text": "10 December"}, "after": 1, "purpose": "Reply to it [D2.1]"}
    kept = days_as_kept({"last_days": [both], "reply": "25 December 2026", "other": {"day": "25 December 2026", "purpose": "[D2.1]"}})
    assert kept == {"last_days": [both | {"after": None, "purpose": "Reply to it"}], "reply": "25 December 2026", "other": {"day": "25 December 2026", "purpose": "[D2.1]"}}
    assert days_as_kept("text") == "text" and days_as_kept(None) is None
