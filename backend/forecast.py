"""The plan run forward month by month, joined to what actually happened.

Forward: every income, bill and transfer on its schedule, with worked-out
top-ups recalculated as they would be, from today's balances. Spending cards
and private accounts are treated as spent: what goes onto them is gone, so
they aren't projected.

Backward: each account's balance at the end of past months, rebuilt from its
current balance and the transactions held since.
"""

from datetime import date, timedelta

from backend.overview import apply_running_balances, build_events, plan_context

MAX_MONTHS = 60


def _month(d):
    return d.isoformat()[:7]


def _add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def _r(x):
    return round(x + 0.0, 2)


def projected_accounts(accounts):
    """Accounts whose balance can be projected: not private, not a spending card."""
    return [a for a in accounts if not a.get("private") and a.get("role") != "spending"]


def run(profiles, settings, income, items, accounts, transfers, today, months, transactions=()):
    months = max(1, min(int(months), MAX_MONTHS))
    end = _add_months(today.replace(day=1), months + 1)
    tracked = projected_accounts(accounts)
    tracked_ids = {a["id"] for a in tracked}
    by_id = {a["id"]: a for a in accounts}

    _, household, amounts, funded = plan_context(profiles, settings, income, items, transfers, today, end)
    events = build_events(profiles, income, items, today, end, transfers, amounts, funded)
    apply_running_balances(events, tracked)

    # Where each transfer goes, to sort its outflow into a kind.
    to_role = {t["id"]: by_id.get(t["to_account_id"], {}) for t in transfers}

    keys = [_month(_add_months(today.replace(day=1), i)) for i in range(months + 1)]
    flows = {k: {"income": 0.0, "needs": 0.0, "wants": 0.0, "topups": 0.0, "savings": 0.0} for k in keys}
    lows = {k: {} for k in keys}
    balance = {a["id"]: a["balance"] for a in tracked}
    month_end = {}
    current = keys[0]
    for e in events:
        k = _month(e["date"])
        if k not in flows:
            continue
        while current != k:
            month_end[current] = dict(balance)
            current = keys[keys.index(current) + 1]
        if e["kind"] == "income":
            flows[k]["income"] += e["amount"]
        elif e["kind"] in ("needs", "wants"):
            flows[k][e["kind"]] += -e["amount"]
        elif e.get("leg") == "transfer_out":
            dest = to_role.get(e["source"]["id"], {})
            if dest.get("private") or dest.get("role") == "spending":
                flows[k]["topups"] += -e["amount"]
            elif dest.get("role") == "savings":
                flows[k]["savings"] += -e["amount"]
        acc = e.get("account_id")
        if acc in tracked_ids and e.get("balance_after") is not None:
            balance[acc] = e["balance_after"]
            low = lows[k].get(acc)
            if low is None or e["balance_after"] < low["balance"]:
                lows[k][acc] = {"balance": e["balance_after"], "date": e["date"].isoformat(), "name": e["name"]}
    while current != keys[-1]:
        month_end[current] = dict(balance)
        current = keys[keys.index(current) + 1]
    month_end[keys[-1]] = dict(balance)

    forecast = []
    for k in keys:
        f = {key: _r(v) for key, v in flows[k].items()}
        f["net"] = _r(f["income"] - f["needs"] - f["wants"] - f["topups"] - f["savings"])
        forecast.append({
            "month": k, "balances": {str(i): _r(v) for i, v in month_end[k].items()},
            "lows": {str(i): v for i, v in lows[k].items()}, **f,
        })

    # Past month-ends from transactions: balance then = balance now less
    # everything that landed after that month ended.
    history = []
    by_acc = {}
    for t in transactions:
        if t["account_id"] in tracked_ids:
            by_acc.setdefault(t["account_id"], []).append(t)
    if by_acc:
        first = min(min(t["date"] for t in ts) for ts in by_acc.values())
        m = date.fromisoformat(first[:7] + "-01")
        while _month(m) < _month(today):
            month_end_day = (_add_months(m, 1) - timedelta(days=1)).isoformat()
            balances = {}
            for acc_id, ts in by_acc.items():
                if min(t["date"] for t in ts)[:7] > _month(m):
                    continue
                later = sum(t["amount"] for t in ts if t["date"] > month_end_day)
                balances[str(acc_id)] = _r(by_id[acc_id]["balance"] - later)
            history.append({"month": _month(m), "balances": balances})
            m = _add_months(m, 1)

    return {
        "today": today.isoformat(),
        "accounts": [{"id": a["id"], "name": a["name"], "owner": a.get("owner", ""), "role": a["role"],
                      "balance": a["balance"]} for a in tracked],
        "history": history,
        "forecast": forecast,
        "household": household,
    }
