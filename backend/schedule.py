import calendar
from datetime import date, timedelta


def _clamped(year, month, day):
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, last))


def _next_month(year, month):
    month += 1
    if month > 12:
        return year + 1, 1
    return year, month


def _next_monthday(day, from_date, inclusive):
    candidate = _clamped(from_date.year, from_date.month, day)
    if candidate > from_date or (inclusive and candidate == from_date):
        return candidate
    year, month = _next_month(from_date.year, from_date.month)
    return _clamped(year, month, day)


def _weekday_ordinal_in_month(year, month, weekday, week_ordinal):
    last_day = calendar.monthrange(year, month)[1]
    if week_ordinal == -1:
        d = date(year, month, last_day)
        while d.weekday() != weekday:
            d -= timedelta(days=1)
        return d
    d = date(year, month, 1)
    while d.weekday() != weekday:
        d += timedelta(days=1)
    return d + timedelta(days=7 * (week_ordinal - 1))


def _next_weekday_ordinal(weekday, week_ordinal, from_date, inclusive):
    candidate = _weekday_ordinal_in_month(from_date.year, from_date.month, weekday, week_ordinal)
    if candidate > from_date or (inclusive and candidate == from_date):
        return candidate
    year, month = _next_month(from_date.year, from_date.month)
    return _weekday_ordinal_in_month(year, month, weekday, week_ordinal)


def _next_interval_weeks(anchor_date, interval_weeks, from_date, inclusive):
    days_per_cycle = interval_weeks * 7
    delta = (from_date - anchor_date).days
    if delta < 0:
        return anchor_date
    if delta == 0:
        return anchor_date if inclusive else anchor_date + timedelta(days=days_per_cycle)
    cycles = -(-delta // days_per_cycle)  # ceil division
    candidate = anchor_date + timedelta(days=cycles * days_per_cycle)
    if candidate == from_date and not inclusive:
        candidate += timedelta(days=days_per_cycle)
    return candidate


def next_occurrence(schedule, from_date, inclusive=True):
    stype = schedule["type"]
    if stype in ("monthday", "weekday_ordinal") and schedule.get("anchor_date"):
        # An optional start date: nothing falls before it.
        start = schedule["anchor_date"]
        if isinstance(start, str):
            start = date.fromisoformat(start)
        if from_date < start:
            from_date, inclusive = start, True
    if stype == "monthday":
        return _next_monthday(schedule["day"], from_date, inclusive)
    if stype == "weekday_ordinal":
        return _next_weekday_ordinal(schedule["weekday"], schedule["week_ordinal"], from_date, inclusive)
    if stype == "interval_weeks":
        anchor = schedule["anchor_date"]
        if isinstance(anchor, str):
            anchor = date.fromisoformat(anchor)
        return _next_interval_weeks(anchor, schedule["interval_weeks"], from_date, inclusive)
    if stype == "once":
        # A one-off date (used by transfers). None once it has passed.
        anchor = schedule["anchor_date"]
        if isinstance(anchor, str):
            anchor = date.fromisoformat(anchor)
        if anchor > from_date or (inclusive and anchor == from_date):
            return anchor
        return None
    raise ValueError(f"unknown schedule type: {stype}")


def normalize_schedule(sched):
    return {
        "type": sched["type"],
        "day": sched.get("day"),
        "weekday": sched.get("weekday"),
        "week_ordinal": sched.get("week_ordinal"),
        "interval_weeks": sched.get("interval_weeks"),
        "anchor_date": sched.get("anchor_date"),
    }


def schedule_from_row(row):
    return {
        "type": row["schedule_type"],
        "day": row["schedule_day"],
        "weekday": row["weekday"],
        "week_ordinal": row["week_ordinal"],
        "interval_weeks": row["interval_weeks"],
        "anchor_date": row["anchor_date"],
    }
