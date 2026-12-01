"""One budget for the whole household.

Everyone's income goes into one pot and is split by the household's
percentages (Needs / Wants / Savings). Every bill keeps who it's for (its
profile) and which account pays it, so each person's share can be seen.

Wants are shared out first: each person gets their share of the Wants pot,
their own Wants items (subscriptions) come out of that share, and the rest is
what their spending card gets.

Amounts are compared per month. Something paid every 4 weeks lands 13 times a
year, so it counts as 13/12 of a payment each month.
"""

BUCKETS = ("needs", "wants", "savings")


def per_month(amount, schedule):
    """Monthly equivalent of an amount on a schedule."""
    kind = (schedule or {}).get("type")
    if kind == "interval_weeks":
        weeks = (schedule.get("interval_weeks") or 1)
        return amount * 52 / 12 / weeks
    if kind == "once":
        return 0.0
    # Day of month, nth weekday of month, or undated (a monthly allowance).
    return amount


def _r(x):
    return round(x + 0.0, 2)


def household_profile(profiles):
    return next((p for p in profiles if p["kind"] == "household"), None)


def enabled(profiles):
    """The household budget is on once anyone has a share of the Wants."""
    return any((p.get("wants_share") or 0) > 0 for p in profiles)


def household_budget(profiles, settings, income, items):
    house = household_profile(profiles)
    s = settings[house["id"]] if house else None
    total = sum(per_month(i["amount"], i["schedule"]) for i in income)
    pcts = {b: (s[f"{b}_pct"] if s else 0.0) for b in BUCKETS}
    labels = {b: (s[f"{b}_label"] if s else b.capitalize()) for b in BUCKETS}

    monthly = [{**it, "monthly": per_month(it["amount"], it["schedule"])} for it in items]
    buckets = {}
    for b in BUCKETS:
        planned = sum(it["monthly"] for it in monthly if it["bucket"] == b)
        target = total * pcts[b]
        buckets[b] = {
            "label": labels[b], "target_pct": pcts[b], "target": _r(target),
            "planned": _r(planned), "pct": round(planned / total, 4) if total else 0.0,
            "room": _r(target - planned),
        }

    wants_pool = total * pcts["wants"]
    people = []
    for p in profiles:
        mine = [it for it in monthly if it["profile_id"] == p["id"]]
        share = p.get("wants_share") or 0.0
        wants_items = sum(it["monthly"] for it in mine if it["bucket"] == "wants")
        half = wants_pool * share
        people.append({
            "id": p["id"], "name": p["name"], "kind": p["kind"], "wants_share": share,
            "needs": _r(sum(it["monthly"] for it in mine if it["bucket"] == "needs")),
            "wants": _r(wants_items),
            "savings": _r(sum(it["monthly"] for it in mine if it["bucket"] == "savings")),
            "essential": _r(sum(it["monthly"] for it in mine if it.get("essential"))),
            "wants_allowance": _r(half),
            # What's left of their share for their own card once their own
            # Wants items are paid. Only people with a share get a card.
            "card": _r(max(0.0, half - wants_items)) if share > 0 else 0.0,
            "over": _r(wants_items - half) if share > 0 and wants_items > half else 0.0,
        })

    return {
        "enabled": enabled(profiles),
        "income": _r(total),
        "buckets": buckets,
        "essential": _r(sum(it["monthly"] for it in monthly if it.get("essential"))),
        "people": people,
        "reset_profile_id": house["id"] if house else None,
    }
