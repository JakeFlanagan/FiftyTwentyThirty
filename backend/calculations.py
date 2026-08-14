import calendar
from datetime import date

BUCKET_PERCENTAGES = {"needs": 0.5, "wants": 0.3, "savings": 0.2}


def total_income(sources):
    return sum(s["amount"] for s in sources)


def bucket_target(income, bucket):
    return income * BUCKET_PERCENTAGES[bucket]


def bucket_actual(line_items, bucket):
    return sum(li["amount"] for li in line_items if li["bucket"] == bucket)


def bucket_actual_pct(actual, income):
    if income == 0:
        return 0.0
    return actual / income


def available_to_spend(target, actual):
    return target - actual


def used(line_items):
    return sum(li["amount"] for li in line_items)


def free(income, used_amount):
    return income - used_amount


def _clamped_date(year, month, day):
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, last_day))


def days_remaining(today, reset_day):
    if today.day < reset_day:
        candidate = _clamped_date(today.year, today.month, reset_day)
    else:
        year, month = today.year, today.month + 1
        if month > 12:
            month = 1
            year += 1
        candidate = _clamped_date(year, month, reset_day)
    return (candidate - today).days


def burn_rate(available, days_left):
    if days_left <= 0 or available <= 0:
        return {"daily": 0.0, "weekly": 0.0}
    daily = available / days_left
    weekly = min(daily * 7, available)
    return {"daily": daily, "weekly": weekly}
