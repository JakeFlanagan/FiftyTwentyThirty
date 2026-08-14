from datetime import date
from backend.calculations import (
    total_income,
    bucket_target,
    bucket_actual,
    bucket_actual_pct,
    available_to_spend,
    used,
    free,
    days_remaining,
    burn_rate,
)


def test_total_income_sums_multiple_sources():
    sources = [{"amount": 2500.00}, {"amount": 800.00}]
    assert round(total_income(sources), 2) == 3300.00


def test_bucket_target_percentages():
    assert bucket_target(1000, "needs") == 500
    assert bucket_target(1000, "wants") == 300
    assert bucket_target(1000, "savings") == 200


def test_bucket_actual_mixed_line_items():
    items = [
        {"bucket": "needs", "amount": 900.00},
        {"bucket": "needs", "amount": 12.00},
        {"bucket": "wants", "amount": 400.00},
        {"bucket": "savings", "amount": 300.00},
    ]
    assert round(bucket_actual(items, "needs"), 2) == 912.00
    assert round(bucket_actual(items, "wants"), 2) == 400.00
    assert round(bucket_actual(items, "savings"), 2) == 300.00


def test_bucket_actual_pct_normal_and_zero_income():
    assert bucket_actual_pct(250, 1000) == 0.25
    assert bucket_actual_pct(100, 0) == 0.0


def test_available_to_spend_goes_negative_when_overallocated():
    assert available_to_spend(300, 345) == -45


def test_available_to_spend_positive_when_under_target():
    assert available_to_spend(300, 200) == 100


def test_used_sums_across_all_buckets():
    items = [{"amount": 900.00}, {"amount": 400.00}, {"amount": 300.00}]
    assert round(used(items), 2) == 1600.00


def test_free_is_income_minus_used():
    assert round(free(2751.48, 1421.93), 2) == 1329.55


def test_days_remaining_excludes_today():
    # today is the 2nd, reset day is the 3rd -> 1 day left in the cycle
    assert days_remaining(date(2026, 1, 2), 3) == 1


def test_days_remaining_on_reset_day_rolls_to_next_cycle():
    # logging on the reset day itself starts a fresh, full cycle
    assert days_remaining(date(2026, 1, 3), 3) == 31


def test_days_remaining_handles_february_non_leap_year():
    assert days_remaining(date(2026, 2, 3), 3) == 28


def test_days_remaining_clamps_reset_day_past_month_end():
    # reset_day 31 requested from Feb 1st; Feb 2026 only has 28 days
    assert days_remaining(date(2026, 2, 1), 31) == 27


def test_days_remaining_handles_30_day_month():
    assert days_remaining(date(2026, 4, 3), 3) == 30


def test_burn_rate_daily_and_weekly():
    result = burn_rate(140, 7)
    assert round(result["daily"], 2) == 20.0
    assert round(result["weekly"], 2) == 140.0


def test_burn_rate_weekly_never_exceeds_available():
    result = burn_rate(10, 1)
    assert round(result["daily"], 2) == 10.0
    assert round(result["weekly"], 2) == 10.0


def test_burn_rate_zero_when_overspent():
    assert burn_rate(-45, 5) == {"daily": 0.0, "weekly": 0.0}


def test_burn_rate_zero_when_no_days_remaining():
    assert burn_rate(50, 0) == {"daily": 0.0, "weekly": 0.0}
