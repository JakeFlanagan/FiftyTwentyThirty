from datetime import date
from backend.schedule import next_occurrence, normalize_schedule, schedule_from_row


def test_monthday_before_day_returns_this_month():
    sched = {"type": "monthday", "day": 15}
    assert next_occurrence(sched, date(2026, 1, 1)) == date(2026, 1, 15)


def test_monthday_on_day_inclusive_returns_today():
    sched = {"type": "monthday", "day": 3}
    assert next_occurrence(sched, date(2026, 1, 3), inclusive=True) == date(2026, 1, 3)


def test_monthday_on_day_exclusive_rolls_to_next_month():
    sched = {"type": "monthday", "day": 3}
    assert next_occurrence(sched, date(2026, 1, 3), inclusive=False) == date(2026, 2, 3)


def test_monthday_clamps_past_month_end():
    sched = {"type": "monthday", "day": 31}
    # Feb 2026 has 28 days
    assert next_occurrence(sched, date(2026, 2, 1)) == date(2026, 2, 28)


def test_monthday_wraps_december_to_january():
    sched = {"type": "monthday", "day": 3}
    assert next_occurrence(sched, date(2026, 12, 3), inclusive=False) == date(2027, 1, 3)


def test_weekday_ordinal_second_friday():
    # 2nd Friday of Jan 2026 is Jan 9th
    sched = {"type": "weekday_ordinal", "weekday": 4, "week_ordinal": 2}
    assert next_occurrence(sched, date(2026, 1, 1)) == date(2026, 1, 9)


def test_weekday_ordinal_last_sunday():
    # Last Sunday of Jan 2026 is Jan 25th
    sched = {"type": "weekday_ordinal", "weekday": 6, "week_ordinal": -1}
    assert next_occurrence(sched, date(2026, 1, 1)) == date(2026, 1, 25)


def test_weekday_ordinal_rolls_to_next_month_when_passed():
    sched = {"type": "weekday_ordinal", "weekday": 4, "week_ordinal": 2}
    assert next_occurrence(sched, date(2026, 1, 10), inclusive=False) == date(2026, 2, 13)


def test_weekday_ordinal_inclusive_returns_today_on_match():
    sched = {"type": "weekday_ordinal", "weekday": 6, "week_ordinal": -1}
    assert next_occurrence(sched, date(2026, 1, 25), inclusive=True) == date(2026, 1, 25)


def test_interval_weeks_every_4_weeks_from_anchor():
    sched = {"type": "interval_weeks", "interval_weeks": 4, "anchor_date": "2026-01-06"}
    # 4 weeks after anchor
    assert next_occurrence(sched, date(2026, 1, 20)) == date(2026, 2, 3)


def test_interval_weeks_before_anchor_returns_anchor():
    sched = {"type": "interval_weeks", "interval_weeks": 4, "anchor_date": "2026-06-01"}
    assert next_occurrence(sched, date(2026, 1, 1)) == date(2026, 6, 1)


def test_interval_weeks_on_cycle_date_inclusive_vs_exclusive():
    sched = {"type": "interval_weeks", "interval_weeks": 4, "anchor_date": "2026-01-06"}
    assert next_occurrence(sched, date(2026, 2, 3), inclusive=True) == date(2026, 2, 3)
    assert next_occurrence(sched, date(2026, 2, 3), inclusive=False) == date(2026, 3, 3)


def test_normalize_schedule_fills_missing_keys_with_none():
    result = normalize_schedule({"type": "monthday", "day": 5})
    assert result == {
        "type": "monthday", "day": 5, "weekday": None,
        "week_ordinal": None, "interval_weeks": None, "anchor_date": None,
    }


def test_schedule_from_row_reads_all_columns():
    row = {
        "schedule_type": "interval_weeks", "schedule_day": None, "weekday": 1,
        "week_ordinal": None, "interval_weeks": 4, "anchor_date": "2026-01-06",
    }
    assert schedule_from_row(row) == {
        "type": "interval_weeks", "day": None, "weekday": 1,
        "week_ordinal": None, "interval_weeks": 4, "anchor_date": "2026-01-06",
    }
