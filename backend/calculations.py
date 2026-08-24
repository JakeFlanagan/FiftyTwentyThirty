def total_income(sources):
    return sum(s["amount"] for s in sources)


def bucket_target(income, pct):
    return income * pct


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


def days_remaining(today, target_date):
    return (target_date - today).days


def burn_rate(available, days_left):
    if days_left <= 0 or available <= 0:
        return {"daily": 0.0, "weekly": 0.0}
    daily = available / days_left
    weekly = min(daily * 7, available)
    return {"daily": daily, "weekly": weekly}
