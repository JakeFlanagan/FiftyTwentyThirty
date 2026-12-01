"""Match planned income, bills and transfers against real transactions.

A planned item counts as done when a transaction on the same account goes the
same way, lands within a few days of the planned date, and is close in amount
(bills drift, so 15% either way). Some companies take one bill as two or three
payments on the same day (a subscription plus an add-on), so a few
transactions that all carry the bill's name and add up to it also count.

An item is missed when its account has transactions reaching past the planned
date plus a grace period and nothing matched. "Reaching" means the newest
transaction actually held, not the last sync: aggregators can sync today and
still only have a bank's data up to last week.
"""

import re
from datetime import date, timedelta
from itertools import combinations

DATE_SLACK_DAYS = 3
GRACE_DAYS = 2
LOOKBACK_DAYS = 10
AMOUNT_TOLERANCE = 0.15
MAX_SPLIT_PARTS = 3


def event_key(e):
    d = e["date"].isoformat() if isinstance(e["date"], date) else e["date"]
    return f"{e['source']['type']}:{e['source']['id']}:{e.get('leg') or ''}:{d}"


def _close(planned, actual):
    if (planned >= 0) != (actual >= 0):
        return False
    return abs(actual - planned) <= max(0.01, AMOUNT_TOLERANCE * abs(planned))


def match(events, transactions):
    """Greedy one-to-one matching. Returns {event_key: transaction}.

    events: dicts with date (date), amount, account_id, source, leg.
    transactions: dicts with id, account_id, date (date or iso), amount.
    """
    by_account = {}
    for t in transactions:
        t = dict(t)
        if isinstance(t["date"], str):
            t["date"] = date.fromisoformat(t["date"])
        by_account.setdefault(t["account_id"], []).append(t)

    used = set()
    out = {}
    for e in sorted(events, key=lambda e: (e["date"], -abs(e["amount"]))):
        if e.get("account_id") is None:
            continue
        best, best_score = None, None
        for t in by_account.get(e["account_id"], []):
            if t["id"] in used or abs((t["date"] - e["date"]).days) > DATE_SLACK_DAYS:
                continue
            if not _close(e["amount"], t["amount"]):
                continue
            score = (round(abs(t["amount"] - e["amount"]), 2), abs((t["date"] - e["date"]).days))
            if best_score is None or score < best_score:
                best, best_score = t, score
        if best:
            used.add(best["id"])
            out[event_key(e)] = best

    # Second pass: bills taken as several payments carrying the bill's name.
    for e in sorted(events, key=lambda e: e["date"]):
        if e.get("account_id") is None or event_key(e) in out:
            continue
        split = _split_match(e, [t for t in by_account.get(e["account_id"], []) if t["id"] not in used])
        if split:
            used.update(p["id"] for p in split["parts"])
            out[event_key(e)] = split
    return out


def _words(text):
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) >= 3}


def _split_match(e, candidates):
    name = _words(e.get("name"))
    if not name:
        return None
    pool = [
        t for t in candidates
        if abs((t["date"] - e["date"]).days) <= DATE_SLACK_DAYS
        and (t["amount"] >= 0) == (e["amount"] >= 0)
        and name & _words(t.get("description"))
    ][:12]
    best, best_score = None, None
    for n in range(2, MAX_SPLIT_PARTS + 1):
        for parts in combinations(pool, n):
            if len({t["date"] for t in parts}) > 1:
                continue
            total = round(sum(t["amount"] for t in parts), 2)
            if not _close(e["amount"], total):
                continue
            score = (round(abs(total - e["amount"]), 2), abs((parts[0]["date"] - e["date"]).days), n)
            if best_score is None or score < best_score:
                best, best_score = (parts, total), score
    if not best:
        return None
    parts, total = best
    return {
        "id": tuple(t["id"] for t in parts), "account_id": e["account_id"], "date": parts[0]["date"],
        "amount": total, "description": " + ".join(t.get("description") or "" for t in parts),
        "parts": list(parts),
    }


def data_through(accounts, transactions=None):
    """How far each account's transactions really reach. With transactions
    given, that's the newest one held (capped at the last sync/import);
    without, the last sync/import date."""
    through = {
        a["id"]: date.fromisoformat(a["txn_through"]) for a in accounts if a.get("txn_through")
    }
    if transactions is None:
        return through
    newest = {}
    for t in transactions:
        d = date.fromisoformat(t["date"]) if isinstance(t["date"], str) else t["date"]
        if d > newest.get(t["account_id"], date.min):
            newest[t["account_id"]] = d
    return {acc: min(d, newest[acc]) for acc, d in through.items() if acc in newest}


def missed(events, matches, accounts, today, dismissed=(), transactions=None):
    """Planned items whose account has data past the grace period but no match."""
    through = data_through(accounts, transactions)
    out = []
    for e in events:
        acc = e.get("account_id")
        if acc not in through or e["date"] > today - timedelta(days=GRACE_DAYS):
            continue
        key = event_key(e)
        if key in matches or key in dismissed:
            continue
        if through[acc] >= e["date"] + timedelta(days=GRACE_DAYS):
            out.append(e)
    return out
