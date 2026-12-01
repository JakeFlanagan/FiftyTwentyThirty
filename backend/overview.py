"""Household overview: who needs attention, what's coming, and where it lands.

Pure functions over plain dicts so the maths can be tested without Flask.
"""

from datetime import date, timedelta

from backend import calculations as calc
from backend import household as hh
from backend import reconcile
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
    while d is not None and d < end and len(found) < _MAX_OCCURRENCES:
        found.append(d)
        d = sched_mod.next_occurrence(schedule, d, inclusive=False)
    return found


def _money(x):
    return round(x + 0.0, 2)


# Same-day order: money arriving first, then moves between accounts, then
# bills, so a payday covers that day's transfers and a transfer covers that
# day's bills, matching how banks usually process them.
_DAY_ORDER = {"income": 0, "transfer_in": 1, "transfer_out": 2}


def build_events(profiles, income, items, start, end, transfers=(), amounts=None, funded=()):
    """Every scheduled income, bill and transfer between start and end, oldest first.

    Savings line items are allocations rather than payments, so they never
    carry a date and never appear here. amounts holds worked-out transfer
    amounts by (transfer id, date). Money going into a private account only
    shows as leaving the account it came from.
    """
    amounts = amounts or {}
    # Bill lines paid for by a top-up (food, fuel) show as that top-up instead.
    funded = set(funded)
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
        if item["bucket"] == "savings" or item["id"] in funded:
            continue
        for d in occurrences(item["schedule"], start, end):
            events.append({
                "date": d, "profile_id": item["profile_id"], "person": names.get(item["profile_id"], ""),
                "kind": item["bucket"], "name": item["name"], "amount": _money(-item["amount"]),
                "account_id": item.get("account_id"), "source": {"type": "line_item", "id": item["id"]},
            })
    for t in transfers:
        for d in occurrences(t["schedule"], start, end):
            amount = amounts.get((t["id"], d), t["amount"])
            base = {"date": d, "kind": "transfer", "source": {"type": "transfer", "id": t["id"]},
                    "auto": t.get("amount_mode", "fixed") != "fixed"}
            events.append({
                **base, "leg": "transfer_out", "profile_id": t["from_profile_id"],
                "person": names.get(t["from_profile_id"], ""), "name": f"\u2192 {t['to_name']}",
                "amount": _money(-amount), "account_id": t["from_account_id"],
            })
            if t.get("to_private"):
                continue
            events.append({
                **base, "leg": "transfer_in", "profile_id": t["to_profile_id"],
                "person": names.get(t["to_profile_id"], ""), "name": f"\u2190 {t['from_name']}",
                "amount": _money(amount), "account_id": t["to_account_id"],
            })
    events.sort(key=lambda e: (e["date"], _DAY_ORDER.get(e.get("leg") or e["kind"], 3), e["name"].lower()))
    return events


def wants_left(budget):
    """The receiver's Wants target for the cycle less the Wants items planned."""
    w = budget["buckets"]["wants"]
    return _money(budget["income"] * w["target_pct"] - w["amount"])


def _cycle(reset, d):
    """The pay cycle (start, next payday) that day d falls in."""
    if reset["type"] == "none":
        return d, d + timedelta(days=7)
    before = occurrences(reset, d - timedelta(days=120), d + timedelta(days=1))
    nxt = sched_mod.next_occurrence(reset, d, inclusive=False)
    return (before[-1] if before else d), (nxt or d + timedelta(days=7))


def allowance_amounts(transfers, budgets, settings, start, end, household=None, items=(), house_id=None):
    """Amounts for transfers that work out their own size, by (id, date).

    wants_weekly: each transfer pays for the days until the next one (a week,
    for a weekly transfer). Days before the receiver's next payday are paid at
    what's left of this cycle's Wants divided by the days left to payday, so
    each transfer re-spreads whatever earlier ones didn't use. Days past
    payday come out of the next cycle's Wants, and that cycle starts with
    those days already paid for.
    """
    out = {}
    use_house = bool(household and household["enabled"] and house_id in settings)
    card = {p["id"]: p["card"] for p in (household or {}).get("people", [])}
    item_by_id = {i["id"]: i for i in items}
    for t in transfers:
        mode = t.get("amount_mode")
        if mode not in ("wants_weekly", "line_weekly") or t["to_profile_id"] not in budgets:
            continue
        pid = t["to_profile_id"]
        if mode == "line_weekly":
            allowance = sum(hh.per_month(item_by_id[i]["amount"], item_by_id[i]["schedule"])
                            for i in t.get("line_item_ids", []) if i in item_by_id)
            reset = sched_mod.schedule_from_row(settings[house_id if house_id in settings else pid])
        elif use_house:
            allowance = card.get(pid, 0.0)
            reset = sched_mod.schedule_from_row(settings[house_id])
        else:
            allowance = max(0.0, wants_left(budgets[pid]))
            reset = sched_mod.schedule_from_row(settings[pid])

        def span(o):
            nxt = sched_mod.next_occurrence(t["schedule"], o, inclusive=False)
            return min(31, (nxt - o).days) if nxt else 7

        def rate(cycle_start):
            _, payday = _cycle(reset, cycle_start)
            return allowance / max(1, (payday - cycle_start).days)

        for d in occurrences(t["schedule"], start, end):
            cycle_start, payday = _cycle(reset, d)
            # Days of this cycle already paid for by the last transfer of the one before.
            left = allowance
            before = occurrences(t["schedule"], cycle_start - timedelta(days=31), cycle_start)
            if before and (before[-1] + timedelta(days=span(before[-1]))) > cycle_start:
                spill = (before[-1] + timedelta(days=span(before[-1])) - cycle_start).days
                left -= rate(cycle_start) * spill
            anchor = t["schedule"].get("anchor_date")
            if not before and anchor and date.fromisoformat(anchor) > cycle_start:
                # Started part-way through this cycle: the days before the
                # first top-up were paid for some other way.
                started = date.fromisoformat(anchor)
                left = allowance * (payday - started).days / max(1, (payday - cycle_start).days)
            for o in occurrences(t["schedule"], cycle_start, payday):
                days_left = (payday - o).days
                covers = span(o)
                this_cycle = left / days_left * min(covers, days_left) if left > 0 else 0.0
                left -= this_cycle
                if o == d:
                    next_cycle = rate(payday) * max(0, covers - days_left)
                    out[(t["id"], d)] = _money(this_cycle + next_cycle)
                    break
    return out


def apply_running_balances(events, accounts):
    """Annotate each event with its account's balance afterwards.

    Balances are taken as current today; anything dated earlier than today is
    assumed to be reflected in them already.
    """
    running = {a["id"]: a["balance"] for a in accounts}
    mins = dict(running)
    lows = {}
    for e in events:
        acc = e["account_id"]
        if e.get("done") and acc in running:
            # Already went through and is in today's balance.
            e["balance_after"] = running[acc]
            e["below_zero"] = False
            continue
        if acc is None or acc not in running:
            e["balance_after"] = None
            e["below_zero"] = False
            continue
        running[acc] = _money(running[acc] + e["amount"])
        e["balance_after"] = running[acc]
        e["below_zero"] = running[acc] < 0
        mins[acc] = min(mins[acc], running[acc])
        if e["below_zero"] and acc not in lows:
            lows[acc] = e
    return lows, mins


def person_budget(settings, income, items, transfers_in=0.0, transfers_out=0.0):
    """One person's plan for a cycle.

    transfers_in/out are recurring moves to or from other people's accounts.
    Moves between a person's own accounts don't change their plan.
    """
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
    return {
        "income": _money(total), "buckets": buckets,
        "transfers_in": _money(transfers_in), "transfers_out": _money(transfers_out),
        "free": _money(calc.free(total, used) + transfers_in - transfers_out),
    }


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
    return {
        "income": _money(total), "buckets": buckets,
        # Moves between people cancel out across the household.
        "transfers_in": 0.0, "transfers_out": 0.0,
        "free": _money(sum(b["free"] for b in budgets)),
    }


def _fmt_day(d):
    return f"{d.day} {d.strftime('%b')}"


def _gbp(x):
    return f"\u2212£{-x:,.2f}" if x < 0 else f"£{x:,.2f}"


# Where to take a top-up from, best first. Bills accounts are never raided,
# and spending money is the last resort.
_SOURCE_RANK = {"income": 0, "savings": 1, "other": 2, "spending": 3}


def suggest_source(short_acc, need, accounts, mins):
    """An account that can spare `need` for the whole window, or None.

    The person's own accounts come first, then anyone else's.
    """
    candidates = [
        a for a in accounts
        if a["id"] != short_acc["id"] and a["role"] in _SOURCE_RANK and mins.get(a["id"], a["balance"]) >= need
    ]
    candidates.sort(key=lambda a: (
        a["profile_id"] != short_acc["profile_id"], _SOURCE_RANK[a["role"]], -mins.get(a["id"], a["balance"]),
    ))
    return candidates[0] if candidates else None


_RENEW_WARN_DAYS = 14


def connection_exceptions(connections, names, today):
    out = []
    for c in connections:
        pid = c.get("profile_id")
        if pid is None:
            continue
        label = c.get("label") or c["provider"]
        base = {"profile_id": pid, "person": names[pid], "figure": None, "account_id": None, "connection_id": c["id"]}
        until = date.fromisoformat(c["valid_until"][:10]) if c.get("valid_until") else None
        if c["status"] == "expired" or (until and until < today):
            out.append({**base, "level": "action", "type": "Reconnect",
                        "detail": f"{label} connection has lapsed, so balances there are no longer updating",
                        "action": "Renew it on the Accounts page and approve in the bank's app"})
        elif c["status"] == "awaiting_approval":
            out.append({**base, "level": "check", "type": "Approve",
                        "detail": f"{label} is waiting for access to be approved in the app",
                        "action": "Approve it in the app, then press Sync on the Accounts page"})
        elif until and (until - today).days <= _RENEW_WARN_DAYS:
            days = (until - today).days
            out.append({**base, "level": "check", "type": "Renewal",
                        "detail": f"{label} connection expires on {_fmt_day(until)}",
                        "action": "Renew it on the Accounts page", "figure_text": f"{days} days"})
        if c["status"] == "error" and c.get("last_error"):
            out.append({**base, "level": "check", "type": "Sync failed", "detail": c["last_error"][:200],
                        "action": "Press Sync on the Accounts page to retry"})
    return out


def missed_exceptions(missed_events, accounts, names):
    acc_by_id = {a["id"]: a for a in accounts}
    out = []
    for e in missed_events:
        acc = acc_by_id.get(e["account_id"])
        acc_name = f"{acc['owner']} {acc['name']}" if acc else "the account"
        if e["kind"] == "transfer":
            kind, action = "Missed transfer", "Make the transfer, or dismiss if it went another way"
        elif e["kind"] == "income":
            kind, action = "Missed income", "Chase it up, or dismiss if it arrived elsewhere"
        else:
            kind, action = "Missed payment", "Check with the bank or payee, or dismiss if it's handled"
        out.append({
            "level": "check", "type": kind, "profile_id": e["profile_id"], "person": names[e["profile_id"]],
            "detail": f"{e['name']} {_gbp(abs(e['amount']))} due {_fmt_day(e['date'])} hasn't shown up in {acc_name}",
            "action": action, "figure": e["amount"], "account_id": e["account_id"],
            "dismiss_key": reconcile.event_key(e),
        })
    return out


def build_exceptions(profiles, accounts, events, lows, mins, budgets, today, extra=()):
    names = {p["id"]: p["name"] for p in profiles}
    out = list(extra)

    for acc in accounts:
        low = lows.get(acc["id"])
        if low:
            need = _money(-low["balance_after"])
            source = suggest_source(acc, need, accounts, mins)
            when = _fmt_day(low["date"])
            if source:
                action = f"Move {_gbp(need)} from {source['owner']} {source['name']} before {when}"
                suggestion = {
                    "from_account_id": source["id"], "to_account_id": acc["id"], "amount": need,
                    "date": (today if low["date"] - timedelta(days=1) < today else low["date"] - timedelta(days=1)).isoformat(),
                }
            else:
                action = f"Top up by {_gbp(need)} before {when}; no account can spare it this fortnight"
                suggestion = None
            out.append({
                "level": "action", "type": "Shortfall", "profile_id": acc["profile_id"],
                "person": names[acc["profile_id"]],
                "detail": f"{acc['name']} goes to {_gbp(low['balance_after'])} on {when} ({low['name']})",
                "action": action, "suggestion": suggestion,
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


def cross_person_transfers(transfers, profile_id):
    """Recurring money moved to and from other people's accounts, per cycle."""
    tin = tout = 0.0
    for t in transfers:
        if t["schedule"]["type"] == "once" or t["from_profile_id"] == t["to_profile_id"]:
            continue
        if t["to_profile_id"] == profile_id:
            tin += t["amount"]
        if t["from_profile_id"] == profile_id:
            tout += t["amount"]
    return tin, tout


def plan_context(profiles, settings, income, items, transfers, start, end):
    """Budgets, the household budget, worked-out transfer amounts between
    start and end, and the bill lines that top-ups pay for."""
    # Budgets compare monthly amounts: a 4-weekly payment counts 13/12 a month.
    m_income = [{**s, "amount": hh.per_month(s["amount"], s["schedule"])} for s in income]
    m_items = [{**i, "amount": hh.per_month(i["amount"], i["schedule"])} for i in items]
    budgets = {}
    for p in profiles:
        tin, tout = cross_person_transfers(transfers, p["id"])
        budgets[p["id"]] = person_budget(
            settings[p["id"]],
            [s for s in m_income if s["profile_id"] == p["id"]],
            [i for i in m_items if i["profile_id"] == p["id"]],
            tin, tout,
        )
    house = hh.household_profile(profiles)
    household = hh.household_budget(profiles, settings, income, items) if house else None
    amounts = allowance_amounts(transfers, budgets, settings, start, end, household, items,
                                house["id"] if house else None)
    funded = {i for t in transfers if t.get("amount_mode") == "line_weekly" for i in t.get("line_item_ids", [])}
    return budgets, household, amounts, funded


def build_overview(profiles, settings, income, items, accounts, today, days, transfers=(),
                   transactions=(), connections=(), dismissed=()):
    start = today
    end = today + timedelta(days=days)
    names = {p["id"]: p["name"] for p in profiles}
    all_accounts = accounts
    # Private accounts have no balance to watch; they're only somewhere money goes.
    accounts = [a for a in all_accounts if not a.get("private")]

    past_start = today - timedelta(days=reconcile.LOOKBACK_DAYS)
    budgets, household, amounts, funded = plan_context(profiles, settings, income, items, transfers, past_start, end)
    house = hh.household_profile(profiles)

    # What should have happened recently, and what actually did.
    past = build_events(profiles, income, items, past_start, today + timedelta(days=1), transfers, amounts, funded)
    matches = reconcile.match(past, transactions)
    missed_events = reconcile.missed(past, matches, accounts, today, set(dismissed), transactions)
    missed_keys = {reconcile.event_key(e) for e in missed_events}

    events = build_events(profiles, income, items, start, end, transfers, amounts, funded)
    for e in events:
        e["done"] = e["date"] == today and reconcile.event_key(e) in matches
    lows, mins = apply_running_balances(events, accounts)
    # Lowest projected balance, counting today's as the starting point.
    lowest = {a["id"]: {"balance": a["balance"], "date": today.isoformat(), "name": "today"} for a in accounts}
    for e in events:
        acc = e.get("account_id")
        if e.get("balance_after") is None or acc is None:
            continue
        if acc not in lowest or e["balance_after"] < lowest[acc]["balance"]:
            lowest[acc] = {"balance": e["balance_after"], "date": e["date"].isoformat(), "name": e["name"]}

    through = {a["id"]: a.get("txn_through") for a in accounts}
    recent = []
    for e in past:
        if e["date"] >= today:
            continue
        key = reconcile.event_key(e)
        t = matches.get(key)
        if t:
            state = "done"
        elif key in missed_keys:
            state = "missed"
        elif key in set(dismissed):
            state = "dismissed"
        else:
            state = "pending" if through.get(e["account_id"]) else "no data"
        recent.append({
            "date": e["date"].isoformat(), "profile_id": e["profile_id"], "person": e["person"],
            "kind": e["kind"], "name": e["name"], "amount": e["amount"], "account_id": e["account_id"],
            "state": state, "key": key,
            "actual": {"date": t["date"].isoformat() if isinstance(t["date"], date) else t["date"],
                       "amount": t["amount"], "description": t.get("description", "")} if t else None,
        })
    recent.sort(key=lambda r: r["date"], reverse=True)

    extra = missed_exceptions(missed_events, accounts, names) + connection_exceptions(connections, names, today)
    checks = budgets
    if household and household["enabled"]:
        # One pot: only the household as a whole can be over-planned, and a
        # person only when their own Wants outrun their share.
        planned = sum(b["planned"] for b in household["buckets"].values())
        checks = {p["id"]: {"free": 0.0} for p in profiles}
        checks[house["id"]] = {"free": _money(household["income"] - planned)}
        for person in household["people"]:
            if person["over"] > 0:
                extra.append({
                    "level": "check", "type": "Wants over share", "profile_id": person["id"],
                    "person": person["name"],
                    "detail": f"{person['name']}'s own Wants come to {_gbp(person['wants'])} a month, "
                              f"{_gbp(person['over'])} more than their share",
                    "action": "Trim a subscription or change the shares in Settings",
                    "figure": -person["over"], "account_id": None,
                })
    exceptions = build_exceptions(profiles, accounts, events, lows, mins, checks, today, extra)

    acc_by_id = {a["id"]: a for a in all_accounts}
    next_event = {}
    for e in events:
        if e["account_id"] is not None and e["account_id"] not in next_event:
            next_event[e["account_id"]] = e

    people = []
    for p in profiles:
        p_accounts = []
        for a in all_accounts:
            if a["profile_id"] != p["id"]:
                continue
            nxt = next_event.get(a["id"])
            low = lows.get(a["id"])
            p_accounts.append({
                **a,
                # Lowest projected balance in the window: what a float has to cover.
                "lowest": lowest.get(a["id"]),
                "next": {"date": nxt["date"].isoformat(), "name": nxt["name"], "amount": nxt["amount"]} if nxt else None,
                "shortfall": {"date": low["date"].isoformat(), "balance": low["balance_after"]} if low else None,
            })
        levels = {x["level"] for x in exceptions if x["profile_id"] == p["id"]}
        status = "action" if "action" in levels else "check" if "check" in levels else "ok"
        sched = sched_mod.schedule_from_row(settings[p["id"]])
        people.append({
            "id": p["id"], "name": p["name"], "kind": p["kind"], "status": status,
            "balance": _money(sum(a["balance"] for a in p_accounts if not a.get("private"))),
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
        "recent": recent,
        "exceptions": exceptions,
        "household": household,
    }
