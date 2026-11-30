"""Household overview: who needs attention, what's coming, and where it lands.

Pure functions over plain dicts so the maths can be tested without Flask.
"""

from datetime import date, timedelta

from backend import calculations as calc
from backend import schedule as sched_mod

BUCKETS = ("needs", "wants", "savings")
STALE_AFTER_DAYS = 7
_MAX_OCCURRENCES = 400


def occurrences(schedule, start, end):
    """Dates a schedule falls on with start <= d < end."""
    if schedule["type"] == "none":
        return []
    found = []
    d = sched_mod.next_occurrence(schedule, start, inclusive=True)
    while d < end and len(found) < _MAX_OCCURRENCES:
        found.append(d)
        d = sched_mod.next_occurrence(schedule, d, inclusive=False)
    return found


def _money(x):
    return round(x + 0.0, 2)


def build_events(profiles, income, items, start, end):
    """Every scheduled income and bill between start and end, oldest first.

    Savings line items are allocations rather than payments, so they never
    carry a date and never appear here.
    """
    names = {p["id"]: p["name"] for p in profiles}
    events = []
    for src in income:
        for d in occurrences(src["schedule"], start, end):
            events.append({
                "date": d, "profile_id": src["profile_id"], "person": names.get(src["profile_id"], ""),
                "kind": "income", "name": src["name"], "amount": _money(src["amount"]),
                "account_id": src.get("account_id"), "source": {"type": "income", "id": src["id"]},
            })
    for item in items:
        if item["bucket"] == "savings":
            continue
        for d in occurrences(item["schedule"], start, end):
            events.append({
                "date": d, "profile_id": item["profile_id"], "person": names.get(item["profile_id"], ""),
                "kind": item["bucket"], "name": item["name"], "amount": _money(-item["amount"]),
                "account_id": item.get("account_id"), "source": {"type": "line_item", "id": item["id"]},
            })
    # Money in before money out on the same day, so a payday covers that
    # day's bills, matching how banks usually process them.
    events.sort(key=lambda e: (e["date"], 0 if e["amount"] >= 0 else 1, e["name"].lower()))
    return events


def apply_running_balances(events, accounts):
    """Annotate each event with its account's balance afterwards.

    Balances are taken as current today; anything dated earlier than today is
    assumed to be reflected in them already.
    """
    running = {a["id"]: a["balance"] for a in accounts}
    lows = {}
    for e in events:
        acc = e["account_id"]
        if acc is None or acc not in running:
            e["balance_after"] = None
            e["below_zero"] = False
            continue
        running[acc] = _money(running[acc] + e["amount"])
        e["balance_after"] = running[acc]
        e["below_zero"] = running[acc] < 0
        if e["below_zero"] and acc not in lows:
            lows[acc] = e
    return lows


def person_budget(settings, income, items):
    total = calc.total_income(income)
    labels = {b: settings[f"{b}_label"] for b in BUCKETS}
    buckets = {}
    for b in BUCKETS:
        amount = calc.bucket_actual(items, b)
        buckets[b] = {
            "label": labels[b],
            "amount": _money(amount),
            "pct": round(calc.bucket_actual_pct(amount, total), 4),
            "target_pct": settings[f"{b}_pct"],
        }
    used = calc.used(items)
    return {"income": _money(total), "buckets": buckets, "free": _money(calc.free(total, used))}


def combine_budgets(budgets):
    total = sum(b["income"] for b in budgets)
    buckets = {}
    for bucket in BUCKETS:
        amount = sum(b["buckets"][bucket]["amount"] for b in budgets)
        # Each person's target is a share of their own income, so the
        # household target is those shares weighted by income.
        target_amount = sum(b["income"] * b["buckets"][bucket]["target_pct"] for b in budgets)
        # People can rename buckets; use the shared name when they all agree.
        labels = {b["buckets"][bucket]["label"] for b in budgets}
        buckets[bucket] = {
            "label": labels.pop() if len(labels) == 1 else bucket.capitalize(),
            "amount": _money(amount),
            "pct": round(amount / total, 4) if total else 0.0,
            "target_pct": round(target_amount / total, 4) if total else 0.0,
        }
    return {"income": _money(total), "buckets": buckets, "free": _money(sum(b["free"] for b in budgets))}


def _fmt_day(d):
    return f"{d.day} {d.strftime('%b')}"


def _gbp(x):
    return f"\u2212£{-x:,.2f}" if x < 0 else f"£{x:,.2f}"


def build_exceptions(profiles, accounts, events, lows, budgets, today):
    names = {p["id"]: p["name"] for p in profiles}
    out = []

    for acc in accounts:
        low = lows.get(acc["id"])
        if low:
            out.append({
                "level": "action", "type": "Shortfall", "profile_id": acc["profile_id"],
                "person": names[acc["profile_id"]],
                "detail": f"{acc['name']} goes to {_gbp(low['balance_after'])} on {_fmt_day(low['date'])} ({low['name']})",
                "action": f"Top up by {_gbp(-low['balance_after'])} before {_fmt_day(low['date'])}",
                "figure": low["balance_after"], "account_id": acc["id"],
            })

    for p in profiles:
        free = budgets[p["id"]]["free"]
        if free < 0:
            out.append({
                "level": "check", "type": "Over-planned", "profile_id": p["id"], "person": p["name"],
                "detail": f"Planned outgoings exceed {p['name']}'s income for the cycle",
                "action": "Trim items or add income on the Budget page",
                "figure": free, "account_id": None,
            })

    for acc in accounts:
        updated = acc.get("balance_updated")
        age = (today - date.fromisoformat(updated)).days if updated else None
        if age is None or age > STALE_AFTER_DAYS:
            out.append({
                "level": "check", "type": "Stale balance", "profile_id": acc["profile_id"],
                "person": names[acc["profile_id"]],
                "detail": f"{acc['name']} balance last updated "
                          + (f"{age} days ago" if age is not None else "never"),
                "action": "Confirm the balance on the Accounts page",
                "figure": None, "account_id": acc["id"],
            })

    unassigned = {}
    for e in events:
        if e["account_id"] is None:
            unassigned.setdefault(e["profile_id"], set()).add((e["source"]["type"], e["source"]["id"]))
    for pid, sources in unassigned.items():
        n = len(sources)
        out.append({
            "level": "info", "type": "No account", "profile_id": pid, "person": names[pid],
            "detail": f"{n} scheduled item{'s' if n != 1 else ''} with no account, so they can't be checked against a balance",
            "action": "Pick an account for each on the Schedule page",
            "figure": None, "account_id": None,
        })

    order = {"action": 0, "check": 1, "info": 2}
    out.sort(key=lambda x: (order[x["level"]], x["person"].lower()))
    return out


def build_overview(profiles, settings, income, items, accounts, today, days):
    start = today
    end = today + timedelta(days=days)
    events = build_events(profiles, income, items, start, end)
    lows = apply_running_balances(events, accounts)

    budgets = {}
    for p in profiles:
        budgets[p["id"]] = person_budget(
            settings[p["id"]],
            [s for s in income if s["profile_id"] == p["id"]],
            [i for i in items if i["profile_id"] == p["id"]],
        )
    exceptions = build_exceptions(profiles, accounts, events, lows, budgets, today)

    acc_by_id = {a["id"]: a for a in accounts}
    next_event = {}
    for e in events:
        if e["account_id"] is not None and e["account_id"] not in next_event:
            next_event[e["account_id"]] = e

    people = []
    for p in profiles:
        p_accounts = []
        for a in accounts:
            if a["profile_id"] != p["id"]:
                continue
            nxt = next_event.get(a["id"])
            low = lows.get(a["id"])
            p_accounts.append({
                **a,
                "next": {"date": nxt["date"].isoformat(), "name": nxt["name"], "amount": nxt["amount"]} if nxt else None,
                "shortfall": {"date": low["date"].isoformat(), "balance": low["balance_after"]} if low else None,
            })
        levels = {x["level"] for x in exceptions if x["profile_id"] == p["id"]}
        status = "action" if "action" in levels else "check" if "check" in levels else "ok"
        sched = sched_mod.schedule_from_row(settings[p["id"]])
        people.append({
            "id": p["id"], "name": p["name"], "kind": p["kind"], "status": status,
            "balance": _money(sum(a["balance"] for a in p_accounts)),
            "accounts": p_accounts,
            "budget": budgets[p["id"]],
            "next_reset": sched_mod.next_occurrence(sched, today, inclusive=False).isoformat(),
            "counts": {lvl: sum(1 for x in exceptions if x["profile_id"] == p["id"] and x["level"] == lvl)
                       for lvl in ("action", "check", "info")},
        })

    for e in events:
        acc = acc_by_id.get(e["account_id"])
        e["account_name"] = f"{acc['owner']} {acc['name']}" if acc else None
        e["date"] = e["date"].isoformat()

    return {
        "today": today.isoformat(),
        "start": start.isoformat(),
        "end": (end - timedelta(days=1)).isoformat(),
        "days": [(start + timedelta(days=i)).isoformat() for i in range(days)],
        "people": people,
        "totals": {
            "balance": _money(sum(a["balance"] for a in accounts)),
            "budget": combine_budgets(list(budgets.values())),
        },
        "events": events,
        "exceptions": exceptions,
    }
